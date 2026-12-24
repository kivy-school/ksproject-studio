from __future__ import annotations

from datetime import datetime, timezone

from carbonkivy.uix.tab import CTab
from kivy.clock import Clock
from kivy.properties import StringProperty
from kivy.utils import get_color_from_hex

from libs.datamodel import datamodel
from View.components.PreviewPane import PreviewPane


def safe_hex_rgba(value: str, fallback: str = "#FFFFFF") -> list[float]:
    raw = (value or "").strip()
    if not raw.startswith("#"):
        raw = "#" + raw
    if len(raw) not in (4, 7, 9):
        raw = fallback
    try:
        return list(get_color_from_hex(raw))
    except Exception:
        return list(get_color_from_hex(fallback))


class AndroidPane(PreviewPane):
    time = StringProperty("12:00")

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.update_time()
        Clock.schedule_interval(self.update_time, 15)

    def update_time(self, *args) -> None:
        self.time = datetime.now(timezone.utc).strftime("%H:%M")


class Miscellaneous(CTab):
    icon_path = StringProperty("")
    icon_preview_path = StringProperty("")
    presplash_path = StringProperty("")
    presplash_preview_path = StringProperty("")
    presplash_color = StringProperty("#FFFFFF")
    presplash_lottie = StringProperty("")

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._syncing = False
        datamodel.bind(revision=self._sync, loaded=self._sync)
        Clock.schedule_once(lambda _dt: self._sync(), 0)

    def _sync(self, *args) -> None:
        self._syncing = True
        try:
            a = datamodel.config.android
            self.icon_path = a.icon
            self.icon_preview_path = datamodel.resolve_asset_path(a.icon)
            self.presplash_path = a.presplash
            self.presplash_preview_path = datamodel.resolve_asset_path(a.presplash)
            self.presplash_color = a.presplash_color or "#FFFFFF"
            self.presplash_lottie = a.presplash_lottie
        finally:
            self._syncing = False

    def set_icon(self, value: str | None) -> None:
        if self._syncing or not datamodel.loaded:
            return
        val = value or ""
        if datamodel.config.android.icon != val:
            datamodel.config.android.icon = val
            datamodel.config.android.enabled = True
            datamodel.notify_changed()

    def set_presplash(self, value: str | None) -> None:
        if self._syncing or not datamodel.loaded:
            return
        val = value or ""
        if datamodel.config.android.presplash != val:
            datamodel.config.android.presplash = val
            datamodel.config.android.enabled = True
            datamodel.notify_changed()

    def set_presplash_color(self, value: str) -> None:
        if self._syncing or not datamodel.loaded:
            return
        val = (value or "").strip() or "#FFFFFF"
        if datamodel.config.android.presplash_color != val:
            datamodel.config.android.presplash_color = val
            datamodel.config.android.enabled = True
            datamodel.notify_changed()

    def set_lottie(self, value: str) -> None:
        if self._syncing or not datamodel.loaded:
            return
        if datamodel.config.android.presplash_lottie != value:
            datamodel.config.android.presplash_lottie = value
            datamodel.config.android.enabled = True
            datamodel.notify_changed()

    def rgba_for_color(self, value: str) -> list[float]:
        return safe_hex_rgba(value)
