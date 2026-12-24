from __future__ import annotations

from carbonkivy.uix.screen import CScreen
from kivy.app import App
from kivy.clock import Clock
from kivy.properties import BooleanProperty, StringProperty

from libs.datamodel import datamodel
from libs.project_schema import (
    format_kv_text,
    format_list_text,
    parse_kv_text,
    parse_list_text,
)
from libs.runner import (
    cmd_apple_archive,
    cmd_apple_build,
    cmd_apple_create_action,
    cmd_apple_devices,
    cmd_apple_run,
    cmd_apple_xcode_open,
)


class Apple(CScreen):
    project_loaded = BooleanProperty(False)

    # iOS
    ios_enabled = BooleanProperty(False)
    ios_bundle_id = StringProperty("")
    ios_min_deploy = StringProperty("15.6")
    ios_dev_team = StringProperty("")
    ios_permissions_text = StringProperty("")
    ios_frameworks_text = StringProperty("")
    ios_site_frameworks_text = StringProperty("")
    ios_info_plist_text = StringProperty("")
    ios_entitlements_text = StringProperty("")
    ios_pre_build = StringProperty("")
    ios_post_build = StringProperty("")

    # macOS
    macos_enabled = BooleanProperty(False)
    macos_bundle_id = StringProperty("")
    macos_min_deploy = StringProperty("11.5")
    macos_dev_team = StringProperty("")
    macos_arm64 = BooleanProperty(True)
    macos_x86_64 = BooleanProperty(True)
    macos_info_plist_text = StringProperty("")
    macos_entitlements_text = StringProperty("")
    macos_pre_build = StringProperty("")
    macos_post_build = StringProperty("")

    # Actions state
    build_variant = StringProperty("debug")
    archive_upload = BooleanProperty(False)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._syncing = False
        datamodel.bind(revision=self._sync, loaded=self._sync)
        Clock.schedule_once(lambda _dt: self._sync(), 0)

    def _sync(self, *args) -> None:
        self._syncing = True
        try:
            self.project_loaded = bool(datamodel.loaded)
            ios = datamodel.config.ios
            self.ios_enabled = ios.enabled
            self.ios_bundle_id = ios.bundle_id
            self.ios_min_deploy = ios.minimum_deployment
            self.ios_dev_team = ios.developer_team
            self.ios_permissions_text = format_list_text(ios.permissions)
            self.ios_frameworks_text = format_list_text(ios.frameworks)
            self.ios_site_frameworks_text = format_list_text(ios.site_frameworks)
            self.ios_info_plist_text = format_kv_text(ios.info_plist)
            self.ios_entitlements_text = format_kv_text(ios.entitlements)
            self.ios_pre_build = ios.pre_build
            self.ios_post_build = ios.post_build

            mac = datamodel.config.macos
            self.macos_enabled = mac.enabled
            self.macos_bundle_id = mac.bundle_id
            self.macos_min_deploy = mac.minimum_deployment
            self.macos_dev_team = mac.developer_team
            self.macos_arm64 = "arm64" in mac.archs
            self.macos_x86_64 = "x86_64" in mac.archs
            self.macos_info_plist_text = format_kv_text(mac.info_plist)
            self.macos_entitlements_text = format_kv_text(mac.entitlements)
            self.macos_pre_build = mac.pre_build
            self.macos_post_build = mac.post_build
        finally:
            self._syncing = False

    def set_ios(self, attr: str, value) -> None:
        if self._syncing or not datamodel.loaded:
            return
        if getattr(datamodel.config.ios, attr, None) != value:
            setattr(datamodel.config.ios, attr, value)
            if attr != "enabled":
                datamodel.config.ios.enabled = True
            datamodel.notify_changed()

    def set_ios_list(self, attr: str, text: str) -> None:
        self.set_ios(attr, parse_list_text(text))

    def set_ios_dict(self, attr: str, text: str) -> None:
        self.set_ios(attr, parse_kv_text(text))

    def set_macos(self, attr: str, value) -> None:
        if self._syncing or not datamodel.loaded:
            return
        if getattr(datamodel.config.macos, attr, None) != value:
            setattr(datamodel.config.macos, attr, value)
            if attr != "enabled":
                datamodel.config.macos.enabled = True
            datamodel.notify_changed()

    def set_macos_arch(self, arch: str, active: bool) -> None:
        if self._syncing or not datamodel.loaded:
            return
        archs = list(datamodel.config.macos.archs)
        if active and arch not in archs:
            archs.append(arch)
        elif not active and arch in archs:
            archs.remove(arch)
        if not archs:
            archs = ["arm64"]
        datamodel.config.macos.archs = archs
        datamodel.config.macos.enabled = True
        datamodel.notify_changed()

    def set_macos_dict(self, attr: str, text: str) -> None:
        self.set_macos(attr, parse_kv_text(text))

    def _run(self, label: str, args: list[str]) -> None:
        app = App.get_running_app()
        if app is not None:
            app.run_ksproject_command(label, args)

    def build_target(self, target: str) -> None:
        self._run(f"Apple {target} build ({self.build_variant})", cmd_apple_build(target, self.build_variant))

    def archive_target(self, target: str) -> None:
        app_ver = self.ids.arc_version.current_text().strip() if "arc_version" in self.ids else ""
        build_no = self.ids.arc_build_no.current_text().strip() if "arc_build_no" in self.ids else ""
        self._run(
            f"Apple {target} archive",
            cmd_apple_archive(
                target,
                variant="release",
                upload=bool(self.archive_upload),
                app_version=app_ver or None,
                build_number=build_no or None,
            ),
        )

    def create_workflow(self, target: str) -> None:
        self._run(f"Create {target} App Store workflow", cmd_apple_create_action(target))

    def list_devices(self, target: str) -> None:
        self._run(f"List {target} devices", cmd_apple_devices(target))

    def run_on_target(self, target: str) -> None:
        if target == "macos":
            self._run("Run macOS app", cmd_apple_run("macos"))
            return
        name_or_uuid = self.ids.apple_target.current_text().strip() if "apple_target" in self.ids else ""
        if not name_or_uuid:
            app = App.get_running_app()
            if app is not None:
                app.notify("Target required", "Enter a simulator/device name or UDID.", status="Warning")
            return
        by_name = not (len(name_or_uuid) == 36 and name_or_uuid.count("-") == 4)
        self._run(f"Run on {target}", cmd_apple_run(target, target=name_or_uuid, by_name=by_name))

    def open_xcode(self) -> None:
        self._run("Open in Xcode", cmd_apple_xcode_open())
