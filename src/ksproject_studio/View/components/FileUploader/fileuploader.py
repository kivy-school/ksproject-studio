import os

from carbonkivy.uix.boxlayout import CBoxLayout
from carbonkivy.uix.fileuploader import CFileUploader
from kivy.properties import ObjectProperty, StringProperty


class FileUploader(CFileUploader, CBoxLayout):
    description = StringProperty("")
    data_source = StringProperty("", allownone=True)
    filters_map = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.filters = {"Images only": ["*.jpg", "*.jpeg", "*.png", "*.ico", "*.svg"]}

    def file_select(self) -> None:
        if self.filters_map:
            self.upload_file(filters=self.filters_map)
        else:
            self.upload_file(filters=self.filters)

    def clear_file(self) -> None:
        self.data_source = ""
        self.description = "No file selected"

    def on_data_source(self, _instance, value: str | None) -> None:
        if value:
            self.description = os.path.basename(value)
        else:
            self.description = "No file selected"

    def on_file(self, _instance: object, value: str | None, *args) -> None:
        if value:
            self.description = os.path.basename(value)
            self.data_source = value
