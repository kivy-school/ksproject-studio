from __future__ import annotations

import os
from pathlib import Path

from carbonkivy.uix.boxlayout import CBoxLayout
from kivy.app import App
from kivy.clock import Clock
from kivy.properties import ObjectProperty, StringProperty

from libs.datamodel import datamodel
from libs.folder_picker import pick_file_async


class FileUploader(CBoxLayout):
    description = StringProperty("")
    data_source = StringProperty("", allownone=True)
    filters_map = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.filters = {"Images only": ["*.jpg", "*.jpeg", "*.png", "*.ico", "*.svg"]}

    def file_select(self) -> None:
        filters = self.filters_map or self.filters
        start_dir = datamodel.project_dir or str(Path.cwd())
        if self.data_source:
            candidate = Path(self.data_source)
            if candidate.parent.is_dir():
                start_dir = str(candidate.parent)

        def _selected(path: str) -> None:
            Clock.schedule_once(lambda _dt: self._apply_file(path), 0)

        def _error(exc: Exception) -> None:
            app = App.get_running_app()
            if app is not None and hasattr(app, "notify"):
                Clock.schedule_once(
                    lambda _dt: app.notify(
                        "File picker unavailable", str(exc), status="Warning"
                    ),
                    0,
                )

        pick_file_async(
            "Select file",
            start_dir,
            filters=filters,
            on_selected=_selected,
            on_error=_error,
        )

    def _apply_file(self, value: str | None) -> None:
        if value:
            self.description = os.path.basename(value)
            self.data_source = value

    def clear_file(self) -> None:
        self.data_source = ""
        self.description = "No file selected"

    def on_data_source(self, _instance, value: str | None) -> None:
        if value:
            self.description = os.path.basename(value)
        else:
            self.description = "No file selected"
