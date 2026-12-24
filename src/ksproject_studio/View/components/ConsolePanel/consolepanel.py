from __future__ import annotations

from carbonkivy.uix.boxlayout import CBoxLayout
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.properties import BooleanProperty, NumericProperty, StringProperty


class ConsolePanel(CBoxLayout):
    """Collapsible build/command output drawer."""

    expanded = BooleanProperty(False)
    running = BooleanProperty(False)
    status_text = StringProperty("Idle")
    status_tone = StringProperty("neutral")
    log_text = StringProperty("")
    line_count = NumericProperty(0)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._lines: list[str] = []

    def toggle_expanded(self) -> None:
        self.expanded = not self.expanded

    def show_panel(self) -> None:
        self.expanded = True

    def clear_log(self) -> None:
        self._lines.clear()
        self.log_text = ""
        self.line_count = 0
        if not self.running:
            self.status_text = "Idle"
            self.status_tone = "neutral"

    def append_line(self, line: str) -> None:
        self._lines.append(line)
        if len(self._lines) > 2000:
            self._lines = self._lines[-2000:]
        self.log_text = "\n".join(self._lines)
        self.line_count = len(self._lines)
        Clock.schedule_once(self._scroll_to_bottom, 0.02)

    def _scroll_to_bottom(self, _dt) -> None:
        sv = self.ids.get("log_scroll")
        if sv is not None:
            sv.scroll_y = 0.0

    def copy_log(self) -> None:
        if self.log_text:
            Clipboard.copy(self.log_text)
