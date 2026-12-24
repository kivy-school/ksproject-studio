from __future__ import annotations

from carbonkivy.uix.boxlayout import CBoxLayout
from kivy.app import App
from kivy.clock import Clock
from kivy.properties import BooleanProperty, StringProperty

from libs.datamodel import datamodel
from libs.project_schema import (
    DEFAULT_API,
    DEFAULT_MIN_API,
    DEFAULT_NDK,
    DEFAULT_NDK_API,
    DEFAULT_SDK,
    format_include_files_text,
    format_kv_text,
    format_list_text,
    parse_include_files_text,
    parse_kv_text,
    parse_list_text,
)
from libs.runner import (
    cmd_android_build,
    cmd_android_create_action,
    cmd_android_devices,
    cmd_android_genkey,
    cmd_android_get_path,
    cmd_android_run,
    cmd_android_sign,
    cmd_android_templates,
)


class Android(CBoxLayout):
    project_loaded = BooleanProperty(False)
    android_enabled = BooleanProperty(False)
    gradle_deps_text = StringProperty("")
    gradle_plugins_text = StringProperty("")
    meta_data_text = StringProperty("")
    include_files_text = StringProperty("")

    # Action controls
    build_variant = StringProperty("debug")
    build_format = StringProperty("apk")  # apk | bundle | aar
    clean_build = BooleanProperty(False)
    force_templates = BooleanProperty(False)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._syncing = False
        datamodel.bind(revision=self._sync, loaded=self._sync)
        Clock.schedule_once(lambda _dt: self._sync(), 0)

    def _sync(self, *args) -> None:
        self._syncing = True
        try:
            self.project_loaded = bool(datamodel.loaded)
            a = datamodel.config.android
            self.android_enabled = a.enabled
            self.gradle_deps_text = format_list_text(a.gradle_dependencies)
            self.gradle_plugins_text = format_list_text(a.gradle_plugins)
            self.meta_data_text = format_kv_text(a.meta_data)
            self.include_files_text = format_include_files_text(a.include_files)
        finally:
            self._syncing = False

    def set_list(self, attr: str, text: str) -> None:
        if self._syncing or not datamodel.loaded:
            return
        datamodel.config.android.enabled = True
        setattr(datamodel.config.android, attr, parse_list_text(text))
        datamodel.notify_changed()

    def set_meta_data(self, text: str) -> None:
        if self._syncing or not datamodel.loaded:
            return
        datamodel.config.android.enabled = True
        datamodel.config.android.meta_data = {
            k: str(v) for k, v in parse_kv_text(text).items()
        }
        datamodel.notify_changed()

    def set_include_files(self, text: str) -> None:
        if self._syncing or not datamodel.loaded:
            return
        datamodel.config.android.enabled = True
        datamodel.config.android.include_files = parse_include_files_text(text)
        datamodel.notify_changed()

    def _run(self, label: str, args: list[str], extra_env: dict[str, str] | None = None) -> None:
        app = App.get_running_app()
        if app is not None:
            app.run_ksproject_command(label, args, extra_env=extra_env)

    def build_app(self, variant: str | None = None, fmt: str | None = None) -> None:
        v = variant or self.build_variant
        f = fmt or self.build_format
        self._run(
            f"Android build ({v}, {f})",
            cmd_android_build(variant=v, fmt=f, clean=bool(self.clean_build)),
        )

    def generate_templates(self) -> None:
        self._run(
            "Generate Android templates",
            cmd_android_templates(force=bool(self.force_templates)),
        )

    def create_workflow(self) -> None:
        self._run("Create Play Store workflow", cmd_android_create_action())

    def sign_artifact(self, bundle: bool = False) -> None:
        env = dict(datamodel.env_values)
        self._run(
            f"Sign Android {'AAB' if bundle else 'APK'} ({self.build_variant})",
            cmd_android_sign(
                variant=self.build_variant,
                bundle=bundle,
                keystore=env.get("KEYSTORE") or None,
                storepass=env.get("STOREPASS") or None,
                keyalias=env.get("KEYALIAS") or None,
                keypass=env.get("KEYPASS") or None,
            ),
            extra_env=env,
        )

    def generate_keystore(self) -> None:
        out = self.ids.gk_out.current_text().strip() if "gk_out" in self.ids else ""
        alias = self.ids.gk_alias.current_text().strip() if "gk_alias" in self.ids else ""
        pw = self.ids.gk_storepass.current_text().strip() if "gk_storepass" in self.ids else ""
        kpw = self.ids.gk_keypass.current_text().strip() if "gk_keypass" in self.ids else ""
        dname = self.ids.gk_dname.current_text().strip() if "gk_dname" in self.ids else ""
        if not (out and alias and pw):
            app = App.get_running_app()
            if app is not None:
                app.notify(
                    "Missing fields",
                    "Provide keystore path, alias, and store password.",
                    status="Warning",
                )
            return
        self._run(
            "Generate keystore",
            cmd_android_genkey(
                out=out,
                storepass=pw,
                keyalias=alias,
                keypass=kpw or None,
                dname=dname or None,
            ),
        )

    def list_devices(self) -> None:
        self._run("List Android devices & AVDs", cmd_android_devices())

    def get_tool_path(self, tool: str) -> None:
        self._run(f"Resolve Android {tool} path", cmd_android_get_path(tool))

    def run_on_target(self, by_name: bool = False) -> None:
        target = (
            self.ids.android_target.current_text().strip()
            if "android_target" in self.ids
            else ""
        )
        if not target:
            app = App.get_running_app()
            if app is not None:
                app.notify("Target required", "Enter a device serial or AVD name.", status="Warning")
            return
        self._run(
            f"Run on {target}",
            cmd_android_run(target=target, variant=self.build_variant, by_name=by_name),
        )

    def open_env_tab(self) -> None:
        app = App.get_running_app()
        if app is not None:
            app.select_nav("env")
