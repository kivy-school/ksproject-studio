from __future__ import annotations

from carbonkivy.uix.boxlayout import CBoxLayout
from carbonkivy.uix.tab import CTab
from kivy.clock import Clock
from kivy.properties import StringProperty

from libs.datamodel import datamodel
from ..PermissionsModal import PermissionsModal


class Permission(CBoxLayout):
    name = StringProperty("")

    def remove_self(self) -> None:
        datamodel.remove_permission(self.name)


class Permissions(CTab):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.modal = PermissionsModal()
        datamodel.bind(revision=self._refresh, loaded=self._refresh)
        Clock.schedule_once(lambda _dt: self._refresh(), 0)

    def _refresh(self, *args) -> None:
        layout = self.ids.get("PermLayout")
        if layout is None:
            return
        layout.clear_widgets()
        for perm in datamodel.config.android.permissions:
            layout.add_widget(Permission(name=perm))

    def launch_modal(self) -> None:
        self.modal.open()
        self.modal.load_initial()

    def add_custom(self) -> None:
        card = self.ids.get("custom_perm_card")
        if card is None:
            return
        val = card.current_text().strip()
        if val:
            datamodel.add_permission(val)
            card.text = ""
