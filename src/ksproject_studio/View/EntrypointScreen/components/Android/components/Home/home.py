from __future__ import annotations

from carbonkivy.uix.tab import CTab
from kivy.clock import Clock
from kivy.properties import BooleanProperty, StringProperty

from libs.datamodel import datamodel


class Home(CTab):
    package_name = StringProperty("")
    version_name = StringProperty("1.0")
    version_code = StringProperty("1")
    min_api = StringProperty("24")
    api = StringProperty("36")
    sdk = StringProperty("36")
    ndk = StringProperty("28c")
    ndk_api = StringProperty("24")
    arm64 = BooleanProperty(True)
    x86_64 = BooleanProperty(False)
    universal_apk = BooleanProperty(True)
    byte_compile_python = BooleanProperty(True)
    global_tools = BooleanProperty(True)
    global_tools_path = StringProperty("")
    sdk_path = StringProperty("")
    ndk_path = StringProperty("")
    java_path = StringProperty("")
    pre_build = StringProperty("")
    post_build = StringProperty("")
    android_enabled = BooleanProperty(False)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._syncing = False
        datamodel.bind(revision=self._sync, loaded=self._sync)
        Clock.schedule_once(lambda _dt: self._sync(), 0)

    def _sync(self, *args) -> None:
        self._syncing = True
        try:
            a = datamodel.config.android
            self.android_enabled = a.enabled
            self.package_name = a.package_name
            self.version_name = a.version_name
            self.version_code = str(a.version_code or 1)
            self.min_api = str(a.min_api) if a.min_api is not None else ""
            self.api = str(a.api) if a.api is not None else ""
            self.sdk = a.sdk
            self.ndk = a.ndk
            self.ndk_api = str(a.ndk_api) if a.ndk_api is not None else ""
            self.arm64 = "arm64-v8a" in a.archs
            self.x86_64 = "x86_64" in a.archs
            self.universal_apk = a.universal_apk
            self.byte_compile_python = a.byte_compile_python
            self.global_tools = a.global_tools
            self.global_tools_path = a.global_tools_path
            self.sdk_path = a.sdk_path
            self.ndk_path = a.ndk_path
            self.java_path = a.java_path
            self.pre_build = a.pre_build
            self.post_build = a.post_build
        finally:
            self._syncing = False

    def set_str(self, attr: str, value: str) -> None:
        if self._syncing or not datamodel.loaded:
            return
        if getattr(datamodel.config.android, attr, None) != value:
            setattr(datamodel.config.android, attr, value)
            datamodel.config.android.enabled = True
            datamodel.notify_changed()

    def set_int(self, attr: str, text: str) -> None:
        if self._syncing or not datamodel.loaded:
            return
        val = int(text.strip()) if text.strip().isdigit() else None
        if getattr(datamodel.config.android, attr, None) != val:
            setattr(datamodel.config.android, attr, val if (attr != "version_code" or val) else 1)
            datamodel.config.android.enabled = True
            datamodel.notify_changed()

    def set_bool(self, attr: str, value: bool) -> None:
        if self._syncing or not datamodel.loaded:
            return
        if getattr(datamodel.config.android, attr, None) != value:
            setattr(datamodel.config.android, attr, bool(value))
            if attr != "enabled":
                datamodel.config.android.enabled = True
            datamodel.notify_changed()

    def set_arch(self, arch: str, active: bool) -> None:
        if self._syncing or not datamodel.loaded:
            return
        archs = list(datamodel.config.android.archs)
        if active and arch not in archs:
            archs.append(arch)
        elif not active and arch in archs:
            archs.remove(arch)
        if not archs:
            archs = ["arm64-v8a"]
        datamodel.config.android.archs = archs
        datamodel.config.android.enabled = True
        datamodel.notify_changed()
