from __future__ import annotations

import ctypes
import os
import platform
import sys
from pathlib import Path

os.environ.setdefault("KIVY_NO_ARGS", "1")

if platform.system() == "Windows":
    _user32 = ctypes.windll.user32
    try:
        # Must run before importing Kivy/SDL2 so metrics and window sizing use true monitor DPI.
        _user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        _user32.SetProcessDpiAwarenessContext.restype = ctypes.c_bool
        if not _user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):  # PER_MONITOR_AWARE_V2
            raise OSError("SetProcessDpiAwarenessContext failed")
    except Exception:
        try:
            if hasattr(ctypes.windll.shcore, "SetProcessDpiAwareness"):
                try:
                    ctypes.windll.shcore.SetProcessDpiAwareness(2)
                except Exception:
                    ctypes.windll.shcore.SetProcessDpiAwareness(1)
            else:
                _user32.SetProcessDPIAware()
        except Exception:
            pass
    try:
        _user32.GetDpiForSystem.argtypes = []
        _user32.GetDpiForSystem.restype = ctypes.c_uint
        _sys_dpi = _user32.GetDpiForSystem() or 96
    except Exception:
        _sys_dpi = 96
    os.environ.setdefault("KIVY_DPI", str(_sys_dpi))
    os.environ.setdefault("KIVY_METRICS_DENSITY", f"{_sys_dpi / 96.0:g}")

sys.path.insert(0, os.path.dirname(__file__))

from kivy.config import Config
from kivy.resources import resource_add_path

resource_add_path(os.path.dirname(__file__))

from libs.config_handler import config_handler

DEFAULT_WIDTH = 1200
DEFAULT_HEIGHT = 720
MIN_WIDTH = 1040
MIN_HEIGHT = 640


def _read_initial_window_size() -> tuple[int, int]:
    """Read saved logical window size from config_handler, falling back to 1200x720."""
    try:
        saved_w = int(config_handler.get("window_width", DEFAULT_WIDTH))
        saved_h = int(config_handler.get("window_height", DEFAULT_HEIGHT))
    except (TypeError, ValueError):
        saved_w, saved_h = DEFAULT_WIDTH, DEFAULT_HEIGHT
    width = max(MIN_WIDTH, saved_w)
    height = max(MIN_HEIGHT, saved_h)
    if platform.system() == "Windows":
        try:
            scale = max(1.0, float(_sys_dpi) / 96.0)
            max_w = max(MIN_WIDTH, int(ctypes.windll.user32.GetSystemMetrics(0) / scale))
            max_h = max(MIN_HEIGHT, int(ctypes.windll.user32.GetSystemMetrics(1) / scale))
            width = min(width, max_w)
            height = min(height, max_h)
        except Exception:
            pass
    return width, height


_init_w, _init_h = _read_initial_window_size()

Config.set("graphics", "window_state", "hidden")
Config.set("graphics", "width", str(_init_w))
Config.set("graphics", "height", str(_init_h))
Config.set("graphics", "minimum_width", str(MIN_WIDTH))
Config.set("graphics", "minimum_height", str(MIN_HEIGHT))
Config.set("graphics", "resizable", "1")
# Windows keeps WS_CAPTION|WS_THICKFRAME via NativeFrame (DWM shadow + Aero Snap).
# Linux/macOS run borderless=1; Wayland additionally uses SDL custom_titlebar hit-test.
Config.set("graphics", "borderless", "0" if platform.system() == "Windows" else "1")
_is_wayland = platform.system() == "Linux" and (
    os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    or (bool(os.environ.get("WAYLAND_DISPLAY")) and not os.environ.get("DISPLAY"))
)
if _is_wayland:
    Config.set("graphics", "custom_titlebar", "1")
Config.set("graphics", "fullscreen", "0")
Config.set("input", "mouse", "mouse,multitouch_on_demand")

import registers  # noqa: E402, F401
from carbonkivy.app import CarbonApp
from carbonkivy.uix.notification import CNotificationToast
from carbonkivy.uix.screen import CScreen
from carbonkivy.uix.screenmanager import CScreenManager
from kivy.clock import Clock, mainthread
from kivy.core.window import Window
from kivy.logger import Logger
from libs.datamodel import datamodel
from libs.folder_picker import pick_directory_async
from libs.native_frame import NativeFrame
from libs.project_schema import parse_studio_args
from libs.runner import CommandRunner, cmd_init
from Model.application_layer_model import ApplicationLayerModel
from View.base_screen import LoadingLayout
from View.components.NewProjectModal import NewProjectModal

try:
    from thorvg_cython import Engine as _ThorvgEngine
except Exception:
    _ThorvgEngine = None

Clock.max_iteration = 60


class UI(CScreenManager):
    pass


class MainScreen(CScreen):
    pass


class KsprojectStudioApp(CarbonApp):
    def __init__(self, initial_dir: Path | None = None, **kwargs) -> None:
        self._initial_dir = initial_dir
        self._runner = CommandRunner()
        self._new_project_modal: NewProjectModal | None = None
        self._save_win_ev = None
        self._window_ready = False
        self.theme = config_handler.get("theme", "Gray100")
        self.native_frame = NativeFrame(
            border_width=5, min_width=MIN_WIDTH, min_height=MIN_HEIGHT
        )
        super().__init__(**kwargs)
        self.title = "KSProject Studio"
        self.load_all_kv_files(os.path.join(self.directory, "View"))
        self.loading_layout = LoadingLayout()
        self.notification = CNotificationToast()
        self.manager_screens = UI()
        self.view_model = ApplicationLayerModel()
        self.entrypoint_view = None
        if _ThorvgEngine is not None:
            try:
                self.engine = _ThorvgEngine()
                self.engine.init()
            except Exception:
                self.engine = None
        else:
            self.engine = None

    def build(self) -> MainScreen:
        self.main_screen = MainScreen(name="main screen")
        self.generate_application_screens()
        self._position_window()
        return self.main_screen

    def _position_window(self) -> None:
        if platform.system() != "Windows":
            return
        try:
            u32 = ctypes.windll.user32
            # Virtual screen bounds support multi-monitor setups cleanly.
            vx = u32.GetSystemMetrics(76)
            vy = u32.GetSystemMetrics(77)
            vw = u32.GetSystemMetrics(78) or u32.GetSystemMetrics(0)
            vh = u32.GetSystemMetrics(79) or u32.GetSystemMetrics(1)
            saved_left = config_handler.get("window_left")
            saved_top = config_handler.get("window_top")
            if isinstance(saved_left, int) and isinstance(saved_top, int):
                if (
                    vx - 40 <= saved_left <= vx + vw - 120
                    and vy - 10 <= saved_top <= vy + vh - 80
                ):
                    Window.left = saved_left
                    Window.top = saved_top
                    return
            sw = u32.GetSystemMetrics(0)
            sh = u32.GetSystemMetrics(1)
            Window.left = max(0, (sw - Window.width) // 2)
            Window.top = max(0, (sh - Window.height) // 2)
        except Exception:
            pass

    def _schedule_save_window_state(self, *_args) -> None:
        if not self._window_ready:
            return
        if self._save_win_ev is not None:
            self._save_win_ev.cancel()
        self._save_win_ev = Clock.schedule_once(self._save_window_state, 0.35)

    def _save_window_state(self, *_args) -> None:
        self._save_win_ev = None
        if self.native_frame.is_minimized():
            return
        if self.native_frame.is_maximized():
            config_handler.update({"window_maximized": True})
            return
        scale = max(1.0, float(Window.dpi or 96.0) / 96.0)
        logical_w = max(MIN_WIDTH, int(round(Window.width / scale)))
        logical_h = max(MIN_HEIGHT, int(round(Window.height / scale)))
        config_handler.update(
            {
                "window_maximized": False,
                "window_width": logical_w,
                "window_height": logical_h,
                "window_left": int(Window.left),
                "window_top": int(Window.top),
            }
        )

    def generate_application_screens(self) -> None:
        import View.screens

        for name_screen, cfg in View.screens.screens.items():
            model = cfg["model"]()
            view = cfg["object"](view_model=model)
            model.add_observer(view)
            view.manager_screens = self.manager_screens
            view.name = name_screen
            if name_screen == "entrypoint screen":
                self.entrypoint_view = view
            self.manager_screens.add_widget(view)

    def on_start(self) -> None:
        self.main_screen.ids.main_layout.add_widget(self.manager_screens)
        datamodel.bind(
            loaded=self._sync_header,
            dirty=self._sync_header,
            project_dir=self._sync_header,
            revision=self._sync_header,
        )
        Window.bind(
            on_key_down=self._on_key_down,
            size=self._on_window_geometry_change,
            left=self._schedule_save_window_state,
            top=self._schedule_save_window_state,
        )

        start_dir = self._initial_dir
        if start_dir is None:
            cwd = Path.cwd()
            if (cwd / "pyproject.toml").is_file():
                start_dir = cwd
        if start_dir is not None:
            ok, msg = datamodel.load_project(start_dir)
            if not ok:
                self.notify("Could not open project", msg, status="Warning")
        self._sync_header()
        start_maximized = bool(config_handler.get("window_maximized", False))
        header_widget = (
            self.entrypoint_view.ids.get("shell_header")
            if self.entrypoint_view is not None
            else None
        )
        self.native_frame.apply(
            is_dark=self.theme in ("Gray90", "Gray100"),
            header_widget=header_widget,
        )

        def _reveal(_dt) -> None:
            self.native_frame.show(maximized=start_maximized)
            self._window_ready = True
            self._sync_window_controls()

        Clock.schedule_once(_reveal, 0)

    def on_stop(self, *args) -> None:
        if self._save_win_ev is not None:
            self._save_win_ev.cancel()
            self._save_win_ev = None
        if self._window_ready:
            self._save_window_state()
        self.loading_state(False, master=self._workspace_host())
        self.native_frame.restore()
        self._runner.cancel()
        datamodel.stop_watching()

    def _on_key_down(self, _window, key, _scancode, _codepoint, modifiers) -> bool:
        if key == ord("s") and ("ctrl" in modifiers or "meta" in modifiers):
            self.save_project()
            return True
        return False

    def _sync_header(self, *args) -> None:
        if self.entrypoint_view is None:
            return
        self.entrypoint_view.is_loaded = bool(datamodel.loaded)
        self.entrypoint_view.is_dirty = bool(datamodel.dirty)
        if datamodel.loaded:
            name = datamodel.config.app_name or Path(datamodel.project_dir).name
            self.entrypoint_view.project_badge = name
            suffix = " *" if datamodel.dirty else ""
            self.title = f"{name} — KSProject Studio{suffix}"
        else:
            self.entrypoint_view.project_badge = "No project"
            self.title = "KSProject Studio"

    def _console(self):
        if self.entrypoint_view is None:
            return None
        return self.entrypoint_view.ids.get("console_panel")

    # ------------------------------------------------------------------
    # Navigation & theme
    # ------------------------------------------------------------------

    def select_nav(self, name: str) -> None:
        if self.entrypoint_view is not None:
            self.entrypoint_view.select_nav(name)

    def toggle_theme(self) -> None:
        self.theme = "White" if self.theme in ("Gray90", "Gray100") else "Gray100"
        config_handler.update({"theme": self.theme})
        if hasattr(self, "native_frame"):
            self.native_frame.sync_theme(is_dark=self.theme in ("Gray90", "Gray100"))

    def _on_window_geometry_change(self, *_args) -> None:
        self._sync_window_controls()
        self._schedule_save_window_state()

    def _sync_window_controls(self, *_args) -> None:
        if self.entrypoint_view is None:
            return
        btn_max = self.entrypoint_view.ids.get("btn_max")
        if btn_max is not None:
            maximized = self.native_frame.is_maximized()
            btn_max.icon = "copy" if maximized else "maximize"
            btn_max.tooltip_text = "Restore" if maximized else "Maximize"

    def drag_window(self, touch=None) -> None:
        self.native_frame.drag_window(touch=touch)

    def minimize_window(self, *_args) -> None:
        self.native_frame.minimize()

    def toggle_maximize(self, *_args) -> None:
        maximized = self.native_frame.toggle_maximize()
        if self.entrypoint_view is not None:
            btn_max = self.entrypoint_view.ids.get("btn_max")
            if btn_max is not None:
                btn_max.icon = "copy" if maximized else "maximize"
                btn_max.tooltip_text = "Restore" if maximized else "Maximize"
        config_handler.update({"window_maximized": bool(maximized)})

    def close_window(self, *_args) -> None:
        self.stop()

    def toggle_console(self) -> None:
        console = self._console()
        if console is not None:
            console.toggle_expanded()

    # ------------------------------------------------------------------
    # Project lifecycle
    # ------------------------------------------------------------------

    def _workspace_host(self):
        if self.entrypoint_view is None:
            return Window
        return self.entrypoint_view.ids.get("workspace_host", Window)

    def open_project_dialog(self) -> None:
        if self._runner.running:
            self.notify("Busy", "Wait for the running command to finish or stop it first.", status="Warning")
            return

        def _selected(folder: str) -> None:
            Clock.schedule_once(lambda _dt: self.open_project(folder), 0)

        def _err(exc: Exception) -> None:
            Clock.schedule_once(
                lambda _dt: self.notify(
                    "Folder picker unavailable", str(exc), status="Warning"
                ),
                0,
            )

        pick_directory_async(
            "Open ksproject folder",
            datamodel.project_dir or str(Path.cwd()),
            on_selected=_selected,
            on_error=_err,
        )

    def open_project(self, folder: str | Path) -> None:
        if self._runner.running:
            self.notify("Busy", "Wait for the running command to finish or stop it first.", status="Warning")
            return
        self.loading_state(True, message="Loading project...")

        def _do_load(_dt) -> None:
            try:
                ok, msg = datamodel.load_project(folder)
                self.notify(
                    "Project loaded" if ok else "Open failed",
                    msg,
                    status="Success" if ok else "Error",
                )
            finally:
                self.loading_state(False)

        Clock.schedule_once(_do_load, 0.05)

    def open_new_project_modal(self) -> None:
        if self._runner.running:
            self.notify("Busy", "Wait for the running command to finish or stop it first.", status="Warning")
            return
        if self._new_project_modal is None:
            self._new_project_modal = NewProjectModal()
        self._new_project_modal.error_text = ""
        self._new_project_modal.open()

    def create_new_project(self, target_dir: Path, app_name: str | None = None) -> None:
        resolved = Path(target_dir).expanduser().resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        args = cmd_init(resolved, app_name=app_name)

        def _after_init(exit_code: int) -> None:
            if exit_code == 0 and (resolved / "pyproject.toml").is_file():
                self.open_project(resolved)

        self.run_ksproject_command(
            f"Create project {resolved.name}",
            args,
            cwd=resolved,
            on_finish=_after_init,
        )

    def save_project(self) -> None:
        ok, msg = datamodel.save()
        self.notify("Saved" if ok else "Save failed", msg, status="Success" if ok else "Error")

    def reload_project(self) -> None:
        if self._runner.running:
            self.notify("Busy", "Wait for the running command to finish or stop it first.", status="Warning")
            return
        self.loading_state(True, message="Reloading pyproject.toml...")

        def _do_reload(_dt) -> None:
            try:
                ok = datamodel.reload_from_disk(notify_only_if_clean=False)
                self.notify(
                    "Reloaded" if ok else "Reload failed",
                    datamodel.status_message,
                    status="Info" if ok else "Warning",
                )
            finally:
                self.loading_state(False)

        Clock.schedule_once(_do_reload, 0.05)

    # ------------------------------------------------------------------
    # Command execution
    # ------------------------------------------------------------------

    def run_ksproject_command(
        self,
        label: str,
        args: list[str],
        cwd: Path | None = None,
        extra_env: dict[str, str] | None = None,
        on_finish=None,
    ) -> None:
        target_cwd = Path(cwd) if cwd is not None else (
            Path(datamodel.project_dir) if datamodel.project_dir else None
        )
        if target_cwd is None:
            self.notify("No project open", "Open or create a project first.", status="Warning")
            return
        if self._runner.running:
            self.notify("Busy", "A ksproject command is already running.", status="Warning")
            return

        workspace = self._workspace_host()
        self.loading_state(True, master=workspace, message=f"Running: {label}...")

        console = self._console()
        if console is not None:
            console.show_panel()
            console.running = True
            console.status_text = f"Running: {label}"
            console.status_tone = "info"
            console.append_line(f"--- {label} ---")

        def _on_line(line: str) -> None:
            if console is not None:
                Clock.schedule_once(lambda _dt, ln=line: console.append_line(ln), 0)

        def _on_done(exit_code: int, elapsed: float) -> None:
            def _finish(_dt) -> None:
                self.loading_state(False, master=workspace)
                if console is not None:
                    console.running = False
                    if exit_code == 0:
                        console.status_text = f"Done ({elapsed:.1f}s)"
                        console.status_tone = "success"
                    else:
                        console.status_text = f"Failed (exit {exit_code})"
                        console.status_tone = "error"
                    console.append_line(f"--- finished in {elapsed:.1f}s (exit {exit_code}) ---")
                self.notify(
                    label,
                    f"Completed in {elapsed:.1f}s" if exit_code == 0 else f"Exited with code {exit_code}",
                    status="Success" if exit_code == 0 else "Error",
                )
                if callable(on_finish):
                    on_finish(exit_code)

            Clock.schedule_once(_finish, 0)

        self._runner.start(
            args,
            target_cwd,
            on_line=_on_line,
            on_done=_on_done,
            extra_env=extra_env,
        )

    def cancel_command(self) -> None:
        self._runner.cancel()
        console = self._console()
        if console is not None:
            console.append_line("[cancelled] Sent terminate signal.")

    # ------------------------------------------------------------------
    # Notifications & overlays
    # ------------------------------------------------------------------

    def notify(
        self,
        title: str = "",
        subtitle: str = "",
        status: str = "Info",
        time_caption_enabled: bool = True,
        *args,
    ) -> None:
        self.notification.title = title
        self.notification.subtitle = subtitle
        self.notification.status = status
        self.notification.time_caption_enabled = time_caption_enabled
        self.notification.open()

    @mainthread
    def loading_state(
        self, state: bool = False, master: object = Window, message: str = "", *args
    ) -> None:
        try:
            existing = getattr(master, "loading_layout", None)
            if state:
                if existing is None:
                    overlay = LoadingLayout(message=message)
                    master.loading_layout = overlay
                    master.add_widget(overlay)
                else:
                    existing.message = message
            elif existing is not None:
                existing.stop()
                master.remove_widget(existing)
                master.loading_layout = None
        except Exception as exc:
            Logger.error(f"KSProjectStudio: Loading State Error {exc}")


def main(*args) -> None:
    ns = parse_studio_args(list(args) if args else None)
    initial_dir = Path(ns.project).expanduser().resolve() if ns.project else None
    KsprojectStudioApp(initial_dir=initial_dir).run()


if __name__ == "__main__":
    main()
