from __future__ import annotations

from pathlib import Path

from carbonkivy.uix.modal import CModal
from kivy.app import App
from kivy.clock import Clock
from kivy.properties import StringProperty

from libs.folder_picker import pick_directory_async


class NewProjectModal(CModal):
    target_dir = StringProperty("")
    app_name = StringProperty("")
    error_text = StringProperty("")

    def browse_folder(self) -> None:
        def _selected(folder: str) -> None:
            Clock.schedule_once(lambda _dt: self._set_folder(folder), 0)

        current = self.ids.dir_card.current_text() if "dir_card" in self.ids else self.target_dir
        pick_directory_async(
            "Select folder for new ksproject",
            current or str(Path.home()),
            on_selected=_selected,
        )

    def _set_folder(self, folder: str) -> None:
        self.target_dir = folder
        if not self.ids.name_card.current_text().strip():
            self.app_name = Path(folder).name

    def create_project(self) -> None:
        folder = self.ids.dir_card.current_text().strip()
        name = self.ids.name_card.current_text().strip()
        if not folder:
            self.error_text = "Choose a target directory."
            return
        self.error_text = ""
        app = App.get_running_app()
        self.dismiss()
        if app is not None:
            app.create_new_project(Path(folder), app_name=name or None)
