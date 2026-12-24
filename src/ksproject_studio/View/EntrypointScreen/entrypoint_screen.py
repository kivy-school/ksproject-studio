from __future__ import annotations

from carbonkivy.behaviors import SelectableBehavior
from carbonkivy.uix.boxlayout import CBoxLayout
from carbonkivy.uix.relativelayout import CRelativeLayout
from kivy.app import App
from kivy.factory import Factory
from kivy.properties import BooleanProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.relativelayout import RelativeLayout

from View.base_screen import BaseScreenView


class StudioHeader(CRelativeLayout):
    """Draggable borderless window header adapted from NfsBrowser / CarbonInstaller."""

    controls_group = ObjectProperty(None, allownone=True)

    def _hit_interactive_child(self, widget, x: float, y: float) -> bool:
        if not widget.collide_point(x, y):
            return False
        if (
            widget is self.controls_group
            or isinstance(widget, ButtonBehavior)
            or (hasattr(widget, "on_press") and hasattr(widget, "state"))
        ):
            return True
        child_x, child_y = (
            widget.to_local(x, y) if isinstance(widget, RelativeLayout) else (x, y)
        )
        for child in widget.children:
            if self._hit_interactive_child(child, child_x, child_y):
                return True
        return False

    def collide_point(self, x: float, y: float) -> bool:
        if not super().collide_point(x, y):
            return False
        local_x, local_y = self.to_local(x, y)
        for child in self.children:
            if self._hit_interactive_child(child, local_x, local_y):
                return False
        return True

    def in_drag_area(self, x: float, y: float) -> bool:
        """Kivy custom_titlebar hook used on Linux Wayland compositors."""
        return self.collide_point(x, y)

    def on_touch_down(self, touch):
        if super().on_touch_down(touch):
            return True
        if super().collide_point(*touch.pos):
            app = App.get_running_app()
            if touch.is_double_tap:
                if hasattr(app, "toggle_maximize"):
                    app.toggle_maximize()
                return True
            if hasattr(app, "drag_window"):
                app.drag_window(touch=touch)
            return True
        return False


Factory.register("StudioHeader", cls=StudioHeader)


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
