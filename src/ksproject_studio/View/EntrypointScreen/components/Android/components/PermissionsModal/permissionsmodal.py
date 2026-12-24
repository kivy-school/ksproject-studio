from __future__ import annotations

import threading

from carbonkivy.behaviors import HoverBehavior
from carbonkivy.uix.boxlayout import CBoxLayout
from carbonkivy.uix.modal import CModal
from kivy.clock import mainthread
from kivy.properties import BooleanProperty, ListProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior

from libs.datamodel import datamodel
from libs.fetch_permissions import COMMON_ANDROID_PERMISSIONS, AndroidPermissionAPI


class NewPermission(HoverBehavior, ButtonBehavior, CBoxLayout):
    name = StringProperty("")
    already_added = BooleanProperty(False)

    def on_release(self) -> None:
        if self.already_added:
            datamodel.remove_permission(self.name)
            self.already_added = False
        else:
            datamodel.add_permission(self.name)
            self.already_added = True


class PermissionsModal(CModal):
    available_perms = ListProperty([])
    is_fetching = BooleanProperty(False)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.api = AndroidPermissionAPI()
        self._all_raw_perms: list[str] = list(COMMON_ANDROID_PERMISSIONS)
        datamodel.bind(revision=lambda *_: self.filter_perms(self._current_query()))

    def _current_query(self) -> str:
        inp = self.ids.get("filter_input")
        return inp.text if inp is not None else ""

    def load_initial(self) -> None:
        self.filter_perms(self._current_query())
        self.fetch(force_refresh=False)

    def fetch(self, force_refresh: bool = False) -> None:
        if self.is_fetching:
            return
        self.is_fetching = True
        threading.Thread(
            target=self._fetch_in_background, args=(force_refresh,), daemon=True
        ).start()

    def _fetch_in_background(self, force_refresh: bool) -> None:
        perms = list(COMMON_ANDROID_PERMISSIONS)
        try:
            perms = self.api.get_permissions(force_refresh=force_refresh)
        finally:
            self._update_ui_data(perms)

    @mainthread
    def _update_ui_data(self, raw_permissions: list[str]) -> None:
        self._all_raw_perms = raw_permissions or list(COMMON_ANDROID_PERMISSIONS)
        self.is_fetching = False
        self.filter_perms(self._current_query())

    def filter_perms(self, text: str) -> None:
        query = (text or "").strip().upper()
        existing = set(datamodel.config.android.permissions)
        filtered = [p for p in self._all_raw_perms if query in p.upper()]
        self.available_perms = [
            {"name": perm, "already_added": perm in existing} for perm in filtered
        ]
