from __future__ import annotations

from carbonkivy.behaviors import SelectableBehavior
from carbonkivy.uix.boxlayout import CBoxLayout
from kivy.app import App
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior

from View.base_screen import BaseScreenView


class NavItem(SelectableBehavior, ButtonBehavior, CBoxLayout):
    label = StringProperty("")
    icon = StringProperty("home")
    target = StringProperty("overview")

    def activate(self) -> None:
        app = App.get_running_app()
        if app is not None:
            app.select_nav(self.target)


class EntrypointScreenView(BaseScreenView):
    active_nav = StringProperty("overview")
    project_badge = StringProperty("No project")
    is_dirty = BooleanProperty(False)
    is_loaded = BooleanProperty(False)

    def select_nav(self, name: str) -> None:
        self.active_nav = name
        mgr = self.ids.get("manager_screens")
        if mgr is not None and mgr.has_screen(name):
            mgr.current = name
