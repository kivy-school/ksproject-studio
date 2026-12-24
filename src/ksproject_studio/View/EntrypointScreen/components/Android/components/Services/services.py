from __future__ import annotations

from carbonkivy.behaviors import HoverBehavior
from carbonkivy.uix.tab import CTab
from kivy.clock import Clock
from kivy.properties import BooleanProperty, NumericProperty, StringProperty

from libs.datamodel import datamodel
from View.components.RoundedBoxLayout import RoundedBoxLayout
from ..ServicesModal import ServicesModal


class Service(HoverBehavior, RoundedBoxLayout):
    index = NumericProperty(-1)
    name = StringProperty("")
    start_type = StringProperty("START_NOT_STICKY")
    entrypoint = StringProperty("")
    foreground = BooleanProperty(False)
    foreground_service_type = StringProperty("")
    notification_title = StringProperty("")
    notification_text = StringProperty("")
    notification_icon = StringProperty("stat_notify_sync")

    def edit_self(self) -> None:
        parent = self.parent
        while parent is not None and not isinstance(parent, Services):
            parent = parent.parent
        if parent is not None and self.index >= 0:
            parent.open_edit(self.index)

    def delete_self(self) -> None:
        if self.index >= 0:
            datamodel.remove_service(self.index)


class Services(CTab):
    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.modal = ServicesModal()
        datamodel.bind(revision=self._refresh, loaded=self._refresh)
        Clock.schedule_once(lambda _dt: self._refresh(), 0)

    def _refresh(self, *args) -> None:
        layout = self.ids.get("ServiceLayout")
        if layout is None:
            return
        layout.clear_widgets()
        for idx, srv in enumerate(datamodel.config.android.services):
            layout.add_widget(
                Service(
                    index=idx,
                    name=srv.name,
                    entrypoint=srv.entrypoint,
                    start_type=srv.start_type,
                    foreground=srv.foreground,
                    foreground_service_type=srv.foreground_service_type,
                    notification_title=srv.notification_title,
                    notification_text=srv.notification_text,
                    notification_icon=srv.notification_icon,
                )
            )

    def launch_modal(self) -> None:
        self.modal.open_for_add()

    def open_edit(self, index: int) -> None:
        if 0 <= index < len(datamodel.config.android.services):
            self.modal.open_for_edit(index, datamodel.config.android.services[index])
