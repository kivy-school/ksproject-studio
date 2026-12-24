from __future__ import annotations

from carbonkivy.uix.screen import CScreen
from kivy.app import App
from kivy.clock import Clock
from kivy.properties import BooleanProperty

from libs.datamodel import datamodel
from libs.env_store import ENV_GROUPS
from View.components.StudioWidgets import FieldCard, SectionHeading


class EnvView(CScreen):
    project_loaded = BooleanProperty(False)

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._inputs: dict[str, FieldCard] = {}
        datamodel.bind(revision=self._refresh, loaded=self._refresh)
        Clock.schedule_once(lambda _dt: self._build_fields(), 0)

    def _build_fields(self) -> None:
        container = self.ids.get("env_container")
        if container is None:
            return
        container.clear_widgets()
        self._inputs.clear()
        for group_title, keys in ENV_GROUPS:
            container.add_widget(
                SectionHeading(
                    title=group_title,
                    subtitle="Stored locally in .env (git-ignored) and loaded automatically by ksproject.",
                )
            )
            for env_key, helper, is_secret in keys:
                card = FieldCard(
                    label=env_key,
                    helper=helper,
                    text=str(datamodel.env_values.get(env_key, "")),
                    password=is_secret,
                )
                self._inputs[env_key] = card
                container.add_widget(card)
        self._refresh()

    def _refresh(self, *args) -> None:
        self.project_loaded = bool(datamodel.loaded)
        for env_key, card in self._inputs.items():
            inp = card.ids.get("field_input")
            if inp is None or not inp.focus:
                card.text = str(datamodel.env_values.get(env_key, ""))

    def save_env(self) -> None:
        updates = {k: card.current_text().strip() for k, card in self._inputs.items()}
        ok, msg = datamodel.save_env_updates(updates)
        app = App.get_running_app()
        if app is not None:
            app.notify("Environment", msg, status="Success" if ok else "Error")
