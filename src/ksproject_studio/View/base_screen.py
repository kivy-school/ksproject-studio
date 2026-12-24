from typing import Literal

from carbonkivy.uix.button import CButtonCircular, CButtonDanger
from carbonkivy.uix.loading import CLoadingLayout
from carbonkivy.uix.modal import CModalCloseButton
from carbonkivy.uix.notification import CNotificationInline, CNotificationToast
from carbonkivy.uix.screen import CScreen
from carbonkivy.uix.shell import UIShellButton
from carbonkivy.uix.textinput import CTextInputTrailingIconButton
from carbonkivy.uix.tooltip import CTooltip
from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.factory import Factory
from kivy.input.providers.mouse import MouseMotionEvent
from kivy.metrics import dp, sp
from kivy.properties import BooleanProperty, NumericProperty, ObjectProperty, OptionProperty, StringProperty
from kivy.uix.modalview import ModalView

from Utility.observer import Observer


def _is_descendant(widget, ancestor) -> bool:
    cur = widget
    seen = set()
    while cur is not None and id(cur) not in seen:
        if cur is ancestor:
            return True
        seen.add(id(cur))
        parent = getattr(cur, "parent", None)
        if parent is cur or parent is Window:
            break
        cur = parent
    return False


def _is_blocked_by_modal(widget) -> bool:
    for child in Window.children:
        if isinstance(child, CTooltip):
            continue
        if isinstance(child, ModalView):
            return not _is_descendant(widget, child)
        break
    return False


class StudioTooltip(CTooltip):
    """Shared compact Carbon tooltip singleton for icon buttons."""

    _instance: "StudioTooltip | None" = None
    _owner = None

    @classmethod
    def get_shared(cls) -> "StudioTooltip":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def show_for(cls, instance, text: str, pointer: str = "Downward") -> None:
        if (
            not text
            or instance is None
            or not instance.get_root_window()
            or instance.opacity == 0
            or _is_blocked_by_modal(instance)
        ):
            return
        tip = cls.get_shared()
        cls._owner = instance
        tip.text = text
        tip.pointer = pointer
        lbl = tip.children[0] if tip.children else None
        if lbl is not None:
            lbl.style = "label_01"
            lbl.font_size = sp(12)
            lbl.text = text
            lbl.text_size = (None, None)
            lbl.size_hint_x = None
            lbl.texture_update()
            natural_w = lbl.texture_size[0] + dp(24)
            target_w = min(dp(288), max(dp(48), natural_w))
            if natural_w > dp(288):
                lbl.size_hint_x = 1
                lbl.text_size = (target_w - dp(20), None)
            else:
                lbl.size_hint_x = 1
                lbl.text_size = (target_w - dp(20), None)
            tip.width = target_w
        tip.set_visibility(instance, True)

    @classmethod
    def hide_for(cls, instance) -> None:
        if cls._instance is not None and (instance is None or cls._owner is instance):
            cls._owner = None
            cls._instance.set_visibility(instance, False)


class TooltipMixin:
    tooltip_text = StringProperty("")
    tooltip_pointer = OptionProperty("Downward", options=["Upward", "Downward"])
    tooltip_delay = NumericProperty(0.18)

    def __init__(self, *args, **kwargs) -> None:
        self._tooltip_ev = None
        super().__init__(*args, **kwargs)
        self.bind(opacity=self._on_tooltip_opacity, parent=self._on_tooltip_parent)

    def _cancel_tooltip(self) -> None:
        if self._tooltip_ev is not None:
            self._tooltip_ev.cancel()
            self._tooltip_ev = None

    def _show_tooltip(self, _dt) -> None:
        self._tooltip_ev = None
        if self.hover and self.tooltip_text and self.opacity > 0 and self.get_root_window():
            StudioTooltip.show_for(self, self.tooltip_text, pointer=self.tooltip_pointer)

    def _on_tooltip_opacity(self, _instance, value) -> None:
        if value == 0:
            self._cancel_tooltip()
            StudioTooltip.hide_for(self)

    def _on_tooltip_parent(self, _instance, parent) -> None:
        if parent is None:
            self._cancel_tooltip()
            StudioTooltip.hide_for(self)

    def on_hover(self, *args) -> None:
        if hasattr(super(), "on_hover"):
            super().on_hover(*args)
        if self.hover and self.tooltip_text and self.opacity > 0 and self.get_root_window():
            if not _is_blocked_by_modal(self):
                self._cancel_tooltip()
                self._tooltip_ev = Clock.schedule_once(self._show_tooltip, self.tooltip_delay)
                return
        self._cancel_tooltip()
        StudioTooltip.hide_for(self)

    def on_press(self, *args) -> None:
        self._cancel_tooltip()
        StudioTooltip.hide_for(self)
        if hasattr(super(), "on_press"):
            super().on_press(*args)

    def on_release(self, *args) -> None:
        self._cancel_tooltip()
        StudioTooltip.hide_for(self)
        if hasattr(super(), "on_release"):
            super().on_release(*args)


class ActiveButton(TooltipMixin, CButtonCircular):
    pass


class ShellIconButton(TooltipMixin, UIShellButton):
    pass


class TrailingIconButton(TooltipMixin, CTextInputTrailingIconButton):
    pass


class ModalCloseButton(TooltipMixin, CModalCloseButton):
    pass


class DangerIconButton(TooltipMixin, CButtonDanger):
    pass


Factory.register("StudioTooltip", cls=StudioTooltip)
Factory.register("ShellIconButton", cls=ShellIconButton)
Factory.register("TrailingIconButton", cls=TrailingIconButton)
Factory.register("ModalCloseButton", cls=ModalCloseButton)
Factory.register("DangerIconButton", cls=DangerIconButton)


class BanLayout(CLoadingLayout):

    def __init__(self, **kwargs) -> None:
        super(BanLayout, self).__init__(**kwargs)

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            # Let children handle it if they want
            super().on_touch_down(touch)
            return True   # <-- stops event from propagating below
        return False

    def on_touch_up(self, touch):
        if self.collide_point(*touch.pos):
            super().on_touch_up(touch)
            return True
        return False


class LoadingLayout(CLoadingLayout):
    message = StringProperty("")
    active = BooleanProperty(True)

    def __init__(self, **kwargs) -> None:
        super(LoadingLayout, self).__init__(**kwargs)

    def stop(self) -> None:
        self.active = False
        indicator = self.ids.get("indicator")
        if indicator is not None:
            indicator.active = False

    def on_touch_down(self, touch):
        if not self.active or self.disabled or self.opacity == 0:
            return False
        if self.collide_point(*touch.pos):
            return True
        return super(LoadingLayout, self).on_touch_down(touch)

    def on_touch_move(self, touch: MouseMotionEvent) -> Literal[True] | None:
        if not self.active or self.disabled or self.opacity == 0:
            return False
        if self.collide_point(*touch.pos):
            return True
        return super(LoadingLayout, self).on_touch_move(touch)

    def on_touch_up(self, touch: MouseMotionEvent) -> Literal[True] | None:
        if not self.active or self.disabled or self.opacity == 0:
            return False
        if self.collide_point(*touch.pos):
            return True
        return super(LoadingLayout, self).on_touch_up(touch)


class BaseScreenView(CScreen, Observer):

    manager_screens = ObjectProperty()
    """
    Screen manager object - :class:`~carbonkivy.uix.screenmanager.CScreenManager`.

    :attr:`manager_screens` is an :class:`~kivy.properties.ObjectProperty`
    and defaults to `None`.
    """

    view_model = ObjectProperty(None, allownone=True)

    def __init__(self, *args, **kwargs) -> None:
        super(BaseScreenView, self).__init__(*args, **kwargs)
        # Often you need to get access to the application object from the view
        # class. You can do this using this attribute.
        self.app = App.get_running_app()

    def on_kv_post(self, base_widget):
        self.notificationt = CNotificationToast()
        self.notificationl = CNotificationInline()
        return super().on_kv_post(base_widget)

    def on_view_model(self, instance: object, value: object) -> None:
        """
        This method is called when the view model is set.
        It adds the view as an observer to the model.
        """
        if value is not None:
            if self.view_model is not None and (not self in self.view_model._observers):
                value.add_observer(self)

    def _clear_widgets_recursive(self, widget):
        """
        Recursively remove all children from given widget.
        """
        for event in Clock.get_events():
            if not event.loop and event.timeout > 0:
                event.cancel()
        remove_widget = widget.remove_widget
        for child in list(widget.children):
            remove_widget(child)
            self._clear_widgets_recursive(child)

    def notify(
        self,
        variant: str = "Inline",
        title: str = "",
        subtitle: str = "",
        status: str = "Info",
        time_caption_enabled: bool = True,
        *args
    ) -> None:
        if variant == "Inline":
            notification = self.notificationl
        else:
            notification = self.notificationt
        notification.title = title
        notification.subtitle = subtitle
        notification.status = status
        notification.time_caption_enabled = time_caption_enabled
        notification.open()
