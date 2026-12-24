from __future__ import annotations

from carbonkivy.behaviors import HoverBehavior
from carbonkivy.uix.boxlayout import CBoxLayout
from carbonkivy.uix.checkbox import CCheckbox
from carbonkivy.uix.radio import CRadioButton
from carbonkivy.uix.toggle import CToggle
from kivy.clock import Clock
from kivy.properties import BooleanProperty, ListProperty, ObjectProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior

from View.components.RoundedBoxLayout import RoundedBoxLayout


class StudioToggle(CToggle):
    """Toggle that flips reliably on the very first click."""

    def on_touch_down(self, touch):
        if self.readonly:
            return True
        if self.collide_point(*touch.pos):
            self.active = not self.active
            self.dispatch("on_toggle")
            return True
        return super(CToggle, self).on_touch_down(touch)


class StudioCheckbox(CCheckbox):
    """CCheckbox supporting passive display inside clickable rows/cards."""

    passive = BooleanProperty(False)

    def on_touch_down(self, touch):
        if self.passive:
            return False
        if touch.button == "left" and self.collide_point(*touch.pos):
            self.active = not self.active
            return True
        return super(CCheckbox, self).on_touch_down(touch)


class StudioRadioButton(CRadioButton):
    """CRadioButton with proper radio semantics (does not unselect on re-click)."""

    passive = BooleanProperty(False)

    def on_touch_down(self, touch):
        if self.passive:
            return False
        if touch.button == "left" and self.collide_point(*touch.pos):
            if not self.selected:
                self.selected = True
            return True
        return super(CRadioButton, self).on_touch_down(touch)


class SectionHeading(CBoxLayout):
    title = StringProperty("")
    subtitle = StringProperty("")


class StatusPill(CBoxLayout):
    text = StringProperty("")
    tone = StringProperty("info")  # info | success | warning | error | neutral


class FieldCard(RoundedBoxLayout):
    label = StringProperty("")
    helper = StringProperty("")
    hint = StringProperty("")
    text = StringProperty("")
    password = BooleanProperty(False)
    readonly = BooleanProperty(False)
    disabled_card = BooleanProperty(False)
    callback = ObjectProperty(None, allownone=True)

    def commit(self, value: str) -> None:
        self.text = value
        if callable(self.callback):
            self.callback(value)

    def current_text(self) -> str:
        inp = self.ids.get("field_input")
        return inp.text if inp is not None else self.text


class ToggleCard(RoundedBoxLayout):
    label = StringProperty("")
    helper = StringProperty("")
    active = BooleanProperty(False)
    callback = ObjectProperty(None, allownone=True)

    def handle_toggle(self, active: bool) -> None:
        self.active = bool(active)
        if callable(self.callback):
            self.callback(bool(active))


class CheckboxCard(HoverBehavior, ButtonBehavior, RoundedBoxLayout):
    label = StringProperty("")
    helper = StringProperty("")
    active = BooleanProperty(False)
    callback = ObjectProperty(None, allownone=True)

    def on_release(self) -> None:
        new_val = not self.active
        self.active = new_val
        if callable(self.callback):
            self.callback(new_val)


class RadioOption(HoverBehavior, ButtonBehavior, CBoxLayout):
    value = StringProperty("")
    label = StringProperty("")
    selected = BooleanProperty(False)
    select_callback = ObjectProperty(None, allownone=True)

    def on_release(self) -> None:
        if callable(self.select_callback):
            self.select_callback(self.value)


class RadioGroupCard(RoundedBoxLayout):
    label = StringProperty("")
    helper = StringProperty("")
    options = ListProperty([])  # sequence of (value, label) tuples
    value = StringProperty("")
    callback = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._rebuild_event = Clock.create_trigger(self._rebuild_options, 0)

    def on_kv_post(self, base_widget) -> None:
        self._rebuild_options()

    def on_options(self, *args) -> None:
        if hasattr(self, "_rebuild_event"):
            self._rebuild_event()

    def on_value(self, *args) -> None:
        self._sync_selection()

    def _rebuild_options(self, *args) -> None:
        container = self.ids.get("options_container")
        if container is None:
            return
        container.clear_widgets()
        for item in self.options:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                val, text = str(item[0]), str(item[1])
            else:
                val = text = str(item)
            container.add_widget(
                RadioOption(
                    value=val,
                    label=text,
                    selected=(val == self.value),
                    select_callback=self._select_value,
                )
            )

    def _sync_selection(self) -> None:
        container = self.ids.get("options_container")
        if container is None:
            return
        for child in container.children:
            if isinstance(child, RadioOption):
                child.selected = (child.value == self.value)

    def _select_value(self, val: str) -> None:
        if val == self.value:
            return
        self.value = val
        self._sync_selection()
        if callable(self.callback):
            self.callback(val)


class MultilineCard(RoundedBoxLayout):
    label = StringProperty("")
    helper = StringProperty("")
    hint = StringProperty("")
    text = StringProperty("")
    callback = ObjectProperty(None, allownone=True)

    def apply_text(self) -> None:
        editor = self.ids.get("editor")
        val = editor.text if editor is not None else self.text
        self.text = val
        if callable(self.callback):
            self.callback(val)

    def current_text(self) -> str:
        editor = self.ids.get("editor")
        return editor.text if editor is not None else self.text


class ActionCard(RoundedBoxLayout):
    title = StringProperty("")
    description = StringProperty("")
    button_text = StringProperty("Run")
    button_icon = StringProperty("play--filled--alt")
    callback = ObjectProperty(None, allownone=True)

    def trigger(self) -> None:
        if callable(self.callback):
            self.callback()
