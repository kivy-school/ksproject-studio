"""Development hot-reload entrypoint for KSProject Studio."""

from __future__ import annotations

import importlib
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

import registers  # noqa: E402, F401
from carbonkivy.app import CarbonApp
from carbonkivy.devtools import LiveApp
from kivy.core.window import Window

from app import KsprojectStudioApp, MainScreen, UI  # noqa: E402

Window.minimum_width = 1040
Window.minimum_height = 640


class KsprojectStudioHotReload(LiveApp, KsprojectStudioApp):
    def __init__(self, **kwargs) -> None:
        self.DEBUG = True
        CarbonApp.__init__(self, **kwargs)
        self.theme = "Gray100"
        LiveApp.__init__(self, **kwargs)

    def build_app(self) -> UI:
        import View.screens

        importlib.reload(View.screens)
        self.manager_screens = UI()
        self.main_screen = MainScreen(name="main screen")
        self.generate_application_screens()
        self.main_screen.ids.main_layout.add_widget(self.manager_screens)
        return self.main_screen


def main() -> None:
    KsprojectStudioHotReload().run()


if __name__ == "__main__":
    main()
