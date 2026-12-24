from __future__ import annotations

from carbonkivy.uix.modal import CModal
from kivy.properties import BooleanProperty, NumericProperty, OptionProperty, StringProperty

from libs.datamodel import datamodel
from libs.project_schema import ServiceSpec

_START_TYPES = ("START_NOT_STICKY", "START_STICKY", "START_REDELIVER_INTENT")


class ServicesModal(CModal):
    mode = OptionProperty("add", options=["add", "edit"])
    edit_index = NumericProperty(-1)

    svc_name = StringProperty("")
    svc_entrypoint = StringProperty("")
    svc_foreground = BooleanProperty(False)
    svc_fg_type = StringProperty("")
    svc_start_type = StringProperty("START_NOT_STICKY")
    svc_notif_title = StringProperty("")
    svc_notif_text = StringProperty("")
    svc_notif_icon = StringProperty("stat_notify_sync")
    error_text = StringProperty("")

    def open_for_add(self) -> None:
        self.mode = "add"
        self.edit_index = -1
        self.svc_name = ""
        self.svc_entrypoint = ""
        self.svc_foreground = False
        self.svc_fg_type = ""
        self.svc_start_type = "START_NOT_STICKY"
        self.svc_notif_title = ""
        self.svc_notif_text = ""
        self.svc_notif_icon = "stat_notify_sync"
        self.error_text = ""
        self.open()

    def open_for_edit(self, index: int, spec: ServiceSpec) -> None:
        self.mode = "edit"
        self.edit_index = index
        self.svc_name = spec.name
        self.svc_entrypoint = spec.entrypoint
        self.svc_foreground = spec.foreground
        self.svc_fg_type = spec.foreground_service_type
        self.svc_start_type = spec.start_type if spec.start_type in _START_TYPES else "START_NOT_STICKY"
        self.svc_notif_title = spec.notification_title
        self.svc_notif_text = spec.notification_text
        self.svc_notif_icon = spec.notification_icon or "stat_notify_sync"
        self.error_text = ""
        self.open()

    def set_start_type(self, value: str) -> None:
        if value in _START_TYPES:
            self.svc_start_type = value

    def save_service(self) -> None:
        name = self.ids.svc_name.current_text().strip()
        if not name:
            self.error_text = "Service name is required."
            return
        spec = ServiceSpec(
            name=name,
            entrypoint=self.ids.svc_entrypoint.current_text().strip(),
            foreground=bool(self.svc_foreground),
            foreground_service_type=self.ids.svc_fg_type.current_text().strip(),
            start_type=self.svc_start_type,
            notification_title=self.ids.svc_notif_title.current_text().strip(),
            notification_text=self.ids.svc_notif_text.current_text().strip(),
            notification_icon=self.ids.svc_notif_icon.current_text().strip() or "stat_notify_sync",
        )
        datamodel.upsert_service(
            spec,
            edit_index=int(self.edit_index) if self.mode == "edit" and self.edit_index >= 0 else None,
        )
        self.dismiss()
