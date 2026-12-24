"""Reactive EventDispatcher project store backed by ``pyproject.toml`` and ``.env``."""

from __future__ import annotations

import os
import threading
import time
import tomllib
from pathlib import Path
from typing import Any

import toml
from kivy.clock import mainthread
from kivy.event import EventDispatcher
from kivy.properties import BooleanProperty, DictProperty, NumericProperty, StringProperty
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from .env_store import load_env, save_env
from .project_schema import (
    ProjectConfig,
    ServiceSpec,
    apply_config_to_toml,
    load_project_dict,
)


class TomlChangeHandler(FileSystemEventHandler):
    """Watches ``pyproject.toml`` for external edits and triggers a safe reload."""

    def __init__(self, store: "ProjectStore", toml_path: Path) -> None:
        super().__init__()
        self.store = store
        self.toml_path = os.path.abspath(str(toml_path))
        self._pause_until = 0.0

    def pause_temporarily(self, seconds: float = 1.5) -> None:
        self._pause_until = time.monotonic() + seconds

    def on_modified(self, event) -> None:
        if event.is_directory:
            return
        if time.monotonic() < self._pause_until:
            return
        if os.path.abspath(event.src_path) == self.toml_path:
            self._schedule_reload()

    @mainthread
    def _schedule_reload(self) -> None:
        if time.monotonic() < self._pause_until:
            return
        self.store.reload_from_disk(notify_only_if_clean=True)


class ProjectStore(EventDispatcher):
    """Single source of truth for the currently open ksproject workspace."""

    loaded = BooleanProperty(False)
    dirty = BooleanProperty(False)
    project_dir = StringProperty("")
    pyproject_path = StringProperty("")
    raw_toml = StringProperty("")
    status_message = StringProperty("Open or create a ksproject folder to begin.")
    revision = NumericProperty(0)
    env_values = DictProperty({})

    def __init__(self, initial_dir: Path | None = None, **kwargs) -> None:
        super().__init__(**kwargs)
        self._full_toml: dict[str, Any] = {}
        self.config: ProjectConfig = ProjectConfig()
        self._observer: Observer | None = None
        self._handler: TomlChangeHandler | None = None
        self._lock = threading.Lock()
        if initial_dir is not None:
            self.load_project(initial_dir)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def stop_watching(self) -> None:
        with self._lock:
            obs = self._observer
            self._observer = None
            self._handler = None
        if obs is not None:
            try:
                obs.stop()
                obs.join(timeout=2.0)
            except Exception:
                pass

    def _start_watching(self, toml_path: Path) -> None:
        self.stop_watching()
        handler = TomlChangeHandler(self, toml_path)
        observer = Observer()
        observer.schedule(handler, str(toml_path.parent), recursive=False)
        observer.daemon = True
        try:
            observer.start()
        except Exception:
            return
        with self._lock:
            self._handler = handler
            self._observer = observer

    def load_project(self, folder: Path | str) -> tuple[bool, str]:
        target = Path(folder).expanduser().resolve()
        toml_path = target / "pyproject.toml"
        if not toml_path.is_file():
            msg = f"No pyproject.toml found in {target}"
            self.status_message = msg
            return False, msg

        try:
            full, cfg = load_project_dict(toml_path)
        except Exception as exc:
            msg = f"Failed to parse {toml_path.name}: {exc}"
            self.status_message = msg
            return False, msg

        self._full_toml = full
        self.config = cfg
        self.project_dir = str(target)
        self.pyproject_path = str(toml_path)
        self.raw_toml = toml_path.read_text(encoding="utf-8", errors="replace")
        self.env_values = load_env(target / ".env")
        self.loaded = True
        self.dirty = False
        self.status_message = f"Loaded {cfg.app_name} ({target.name})"
        self.revision += 1
        self._start_watching(toml_path)
        return True, self.status_message

    def reload_from_disk(self, notify_only_if_clean: bool = False) -> bool:
        if not self.project_dir:
            return False
        if notify_only_if_clean and self.dirty:
            self.status_message = "pyproject.toml changed on disk (local edits unsaved)."
            return False
        toml_path = Path(self.pyproject_path)
        if not toml_path.is_file():
            return False
        try:
            full, cfg = load_project_dict(toml_path)
        except Exception as exc:
            self.status_message = f"Reload error: {exc}"
            return False
        self._full_toml = full
        self.config = cfg
        self.raw_toml = toml_path.read_text(encoding="utf-8", errors="replace")
        self.env_values = load_env(Path(self.project_dir) / ".env")
        self.dirty = False
        self.status_message = "Reloaded pyproject.toml from disk."
        self.revision += 1
        return True

    def mark_dirty(self) -> None:
        if not self.loaded:
            return
        self.dirty = True
        updated = apply_config_to_toml(self._full_toml, self.config)
        self.raw_toml = toml.dumps(updated)

    def notify_changed(self) -> None:
        self.mark_dirty()
        self.revision += 1

    def save(self) -> tuple[bool, str]:
        if not self.loaded or not self.pyproject_path:
            return False, "No project loaded."
        try:
            if self._handler is not None:
                self._handler.pause_temporarily(1.5)
            updated = apply_config_to_toml(self._full_toml, self.config)
            rendered = toml.dumps(updated)
            Path(self.pyproject_path).write_text(rendered, encoding="utf-8")
            self._full_toml = updated
            self.raw_toml = rendered
            self.dirty = False
            self.status_message = f"Saved {Path(self.pyproject_path).name}"
            self.revision += 1
            return True, self.status_message
        except Exception as exc:
            msg = f"Failed to save pyproject.toml: {exc}"
            self.status_message = msg
            return False, msg

    def apply_raw_toml(self, text: str) -> tuple[bool, str]:
        if not self.loaded or not self.pyproject_path:
            return False, "No project loaded."
        try:
            parsed = tomllib.loads(text)
        except Exception as exc:
            return False, f"Invalid TOML: {exc}"
        try:
            if self._handler is not None:
                self._handler.pause_temporarily(1.5)
            Path(self.pyproject_path).write_text(text, encoding="utf-8")
            self._full_toml = parsed
            _, cfg = load_project_dict(Path(self.pyproject_path))
            self.config = cfg
            self.raw_toml = text
            self.dirty = False
            self.status_message = "Applied and saved raw pyproject.toml."
            self.revision += 1
            return True, self.status_message
        except Exception as exc:
            return False, f"Failed to write pyproject.toml: {exc}"

    def save_env_updates(self, updates: dict[str, str]) -> tuple[bool, str]:
        if not self.project_dir:
            return False, "No project loaded."
        env_path = Path(self.project_dir) / ".env"
        try:
            save_env(env_path, updates)
            self.env_values = load_env(env_path)
            self.status_message = "Saved .env"
            self.revision += 1
            return True, self.status_message
        except Exception as exc:
            return False, f"Failed to save .env: {exc}"

    # ------------------------------------------------------------------
    # Android list/service helpers
    # ------------------------------------------------------------------

    def add_permission(self, perm: str) -> None:
        clean = perm.strip().upper()
        if clean and clean not in self.config.android.permissions:
            self.config.android.enabled = True
            self.config.android.permissions.append(clean)
            self.notify_changed()

    def remove_permission(self, perm: str) -> None:
        if perm in self.config.android.permissions:
            self.config.android.permissions.remove(perm)
            self.notify_changed()

    def upsert_service(self, spec: ServiceSpec, edit_index: int | None = None) -> None:
        self.config.android.enabled = True
        services = self.config.android.services
        if edit_index is not None and 0 <= edit_index < len(services):
            services[edit_index] = spec
        else:
            services.append(spec)
        self.notify_changed()

    def remove_service(self, index: int) -> None:
        if 0 <= index < len(self.config.android.services):
            self.config.android.services.pop(index)
            self.notify_changed()

    def resolve_asset_path(self, rel_or_abs: str) -> str:
        """Resolve a project-relative image/file path for previews."""
        if not rel_or_abs:
            return ""
        p = Path(rel_or_abs)
        if not p.is_absolute() and self.project_dir:
            p = Path(self.project_dir) / p
        return str(p) if p.is_file() else ""


def _create_default_store() -> ProjectStore:
    cwd = Path.cwd()
    if (cwd / "pyproject.toml").is_file():
        return ProjectStore(initial_dir=cwd)
    return ProjectStore(initial_dir=None)


datamodel = ProjectStore(initial_dir=None)
