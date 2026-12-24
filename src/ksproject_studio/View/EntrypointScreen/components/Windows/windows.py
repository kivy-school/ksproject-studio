from __future__ import annotations

from carbonkivy.uix.screen import CScreen
from kivy.app import App
from kivy.clock import Clock
from kivy.properties import BooleanProperty, StringProperty

from libs.datamodel import datamodel
from libs.project_schema import (
    DEFAULT_TIMESTAMP_URL,
    format_include_files_text,
    parse_include_files_text,
)
from libs.runner import (
    cmd_windows_build,
    cmd_windows_installer,
    cmd_windows_run,
)


class Windows(CScreen):
    project_loaded = BooleanProperty(False)
    win_enabled = BooleanProperty(False)
    python_version = StringProperty("3.13.5")
    publisher = StringProperty("")
    icon = StringProperty("")
    byte_compile_python = BooleanProperty(True)
    include_tkinter = BooleanProperty(False)
    require_admin = BooleanProperty(False)
    installer_path = StringProperty("")
    include_files_text = StringProperty("")
    pre_build = StringProperty("")
    post_build = StringProperty("")

    # Code signing
    sign_cert_thumbprint = StringProperty("")
    sign_cert_file = StringProperty("")
    sign_subject_name = StringProperty("")
    sign_timestamp_url = StringProperty(DEFAULT_TIMESTAMP_URL)
    sign_password_env = StringProperty("")

    # Actions state
    build_variant = StringProperty("release")
    build_format = StringProperty("standalone")
    clean_build = BooleanProperty(False)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._syncing = False
        datamodel.bind(revision=self._sync, loaded=self._sync)
        Clock.schedule_once(lambda _dt: self._sync(), 0)

    def _sync(self, *args) -> None:
        self._syncing = True
        try:
            self.project_loaded = bool(datamodel.loaded)
            w = datamodel.config.windows
            self.win_enabled = w.enabled
            self.python_version = w.python_version
            self.publisher = w.publisher
            self.icon = w.icon
            self.byte_compile_python = w.byte_compile_python
            self.include_tkinter = w.include_tkinter
            self.require_admin = w.require_admin
            self.installer_path = w.installer_path
            self.include_files_text = format_include_files_text(w.include_files)
            self.pre_build = w.pre_build
            self.post_build = w.post_build
            self.sign_cert_thumbprint = w.sign_cert_thumbprint
            self.sign_cert_file = w.sign_cert_file
            self.sign_subject_name = w.sign_subject_name
            self.sign_timestamp_url = w.sign_timestamp_url
            self.sign_password_env = w.sign_password_env
        finally:
            self._syncing = False

    def set_win(self, attr: str, value) -> None:
        if self._syncing or not datamodel.loaded:
            return
        if getattr(datamodel.config.windows, attr, None) != value:
            setattr(datamodel.config.windows, attr, value)
            if attr != "enabled":
                datamodel.config.windows.enabled = True
            datamodel.notify_changed()

    def set_include_files(self, text: str) -> None:
        self.set_win("include_files", parse_include_files_text(text))

    def _run(self, label: str, args: list[str]) -> None:
        app = App.get_running_app()
        if app is not None:
            app.run_ksproject_command(label, args)

    def build_app(self, fmt: str | None = None) -> None:
        target_fmt = fmt or self.build_format
        self._run(
            f"Windows build ({self.build_variant}, {target_fmt})",
            cmd_windows_build(
                variant=self.build_variant,
                fmt=target_fmt,
                clean=bool(self.clean_build),
            ),
        )

    def build_installer(self) -> None:
        override = (
            self.ids.inst_override.current_text().strip()
            if "inst_override" in self.ids
            else ""
        )
        self._run(
            f"Windows installer ({self.build_variant})",
            cmd_windows_installer(
                variant=self.build_variant,
                installer_path=override or None,
                clean=bool(self.clean_build),
            ),
        )

    def run_app(self) -> None:
        self._run("Run Windows exe", cmd_windows_run())

    def open_env_tab(self) -> None:
        app = App.get_running_app()
        if app is not None:
            app.select_nav("env")
