from __future__ import annotations

import os
import sys
import weakref
from pathlib import Path

os.environ.setdefault("KIVY_NO_ARGS", "1")

sys.path.insert(0, os.path.dirname(__file__))

from kivy.config import Config
from kivy.resources import resource_add_path

resource_add_path(os.path.dirname(__file__))

Config.set("graphics", "width", "1360")
Config.set("graphics", "height", "840")
Config.set("graphics", "minimum_width", "1040")
Config.set("graphics", "minimum_height", "640")
Config.set("graphics", "resizable", "1")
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
        super().__init__(**kwargs)
        self.title = "KSProject Studio"
        self.theme = "Gray100"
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
        return self.main_screen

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
        Window.bind(on_key_down=self._on_key_down)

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

    def on_stop(self, *args) -> None:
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

    def toggle_console(self) -> None:
        console = self._console()
        if console is not None:
            console.toggle_expanded()

    # ------------------------------------------------------------------
    # Project lifecycle
    # ------------------------------------------------------------------

    def open_project_dialog(self) -> None:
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
        ok, msg = datamodel.load_project(folder)
        self.notify(
            "Project loaded" if ok else "Open failed",
            msg,
            status="Success" if ok else "Error",
        )

    def open_new_project_modal(self) -> None:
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
        ok = datamodel.reload_from_disk(notify_only_if_clean=False)
        self.notify(
            "Reloaded" if ok else "Reload failed",
            datamodel.status_message,
            status="Info" if ok else "Warning",
        )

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
        self, state: bool = False, master: object = Window, *args
    ) -> None:
        try:
            if state and not getattr(master, "loading_layout", None):
                master.loading_layout = LoadingLayout()
                _ref = weakref.ref(master.loading_layout)
                master.add_widget(master.loading_layout)
                _ref = None
            elif not state and getattr(master, "loading_layout", None):
                master.remove_widget(master.loading_layout)
                master.loading_layout = None
        except Exception as exc:
            Logger.error(f"KSProjectStudio: Loading State Error {exc}")


def main(*args) -> None:
    ns = parse_studio_args(list(args) if args else None)
    initial_dir = Path(ns.project).expanduser().resolve() if ns.project else None
    KsprojectStudioApp(initial_dir=initial_dir).run()


if __name__ == "__main__":
    main()
