from __future__ import annotations

from carbonkivy.uix.screen import CScreen
from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.properties import BooleanProperty, StringProperty

from libs.datamodel import datamodel


class Overview(CScreen):
    project_loaded = BooleanProperty(False)
    project_name = StringProperty("")
    project_version = StringProperty("")
    project_description = StringProperty("")
    requires_python = StringProperty("")
    app_name = StringProperty("")
    bootstrap = StringProperty("kivy")
    raw_toml = StringProperty("")
    android_ready = BooleanProperty(False)
    ios_ready = BooleanProperty(False)
    macos_ready = BooleanProperty(False)
    windows_ready = BooleanProperty(False)
    project_path_label = StringProperty("")

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._syncing = False
        datamodel.bind(revision=self._sync_from_store, loaded=self._sync_from_store)
        Clock.schedule_once(lambda _dt: self._sync_from_store(), 0)

    def _sync_from_store(self, *args) -> None:
        self._syncing = True
        try:
            self.project_loaded = bool(datamodel.loaded)
            self.project_path_label = datamodel.project_dir or "No project opened"
            cfg = datamodel.config
            self.project_name = cfg.project_name
            self.project_version = cfg.project_version
            self.project_description = cfg.project_description
            self.requires_python = cfg.requires_python
            self.app_name = cfg.app_name
            self.bootstrap = cfg.bootstrap
            self.android_ready = cfg.android.enabled
            self.ios_ready = cfg.ios.enabled
            self.macos_ready = cfg.macos.enabled
            self.windows_ready = cfg.windows.enabled
            self.raw_toml = datamodel.raw_toml
            raw_ed = self.ids.get("raw_toml_editor")
            if raw_ed is not None and not raw_ed.focus:
                raw_ed.text = datamodel.raw_toml
            sm = self.ids.get("state_manager")
            if sm is not None:
                target = "loaded" if self.project_loaded else "empty"
                if sm.has_screen(target) and sm.current != target:
                    sm.current = target
        finally:
            self._syncing = False

    def set_field(self, field: str, value: str) -> None:
        if self._syncing or not datamodel.loaded:
            return
        if getattr(datamodel.config, field, None) != value:
            setattr(datamodel.config, field, value)
            datamodel.notify_changed()

    def enable_and_open(self, platform_key: str) -> None:
        if datamodel.loaded:
            cfg = getattr(datamodel.config, platform_key, None)
            if cfg is not None and not cfg.enabled:
                cfg.enabled = True
                datamodel.notify_changed()
        app = App.get_running_app()
        target_map = {
            "android": "android",
            "ios": "apple",
            "macos": "apple",
            "windows": "windows",
        }
        if app is not None:
            app.select_nav(target_map.get(platform_key, "overview"))

    def copy_toml(self) -> None:
        if self.raw_toml:
            Clipboard.copy(self.raw_toml)
            app = App.get_running_app()
            if app is not None:
                app.notify("Copied", "pyproject.toml copied to clipboard.", status="Info")

    def apply_raw_toml(self) -> None:
        ed = self.ids.get("raw_toml_editor")
        if ed is None:
            return
        ok, msg = datamodel.apply_raw_toml(ed.text)
        app = App.get_running_app()
        if app is not None:
            app.notify(
                "pyproject.toml" if ok else "Invalid TOML",
                msg,
                status="Success" if ok else "Error",
            )
