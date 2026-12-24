"""Persistent JSON config handler for KSProject Studio window state and theme."""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_CONFIG_PATH = Path.home() / ".kivyschool" / "studio" / "config.json"


class ConfigHandler:
    def __init__(self, filepath: str | os.PathLike[str] = DEFAULT_CONFIG_PATH) -> None:
        self.filepath = Path(filepath)
        self._ensure_file_exists()

    def _ensure_file_exists(self) -> None:
        try:
            if not self.filepath.exists():
                self.filepath.parent.mkdir(parents=True, exist_ok=True)
                self.filepath.write_text("{}", encoding="utf-8")
        except OSError:
            pass

    def load(self) -> dict:
        try:
            with self.filepath.open("r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def save(self, data: dict) -> None:
        try:
            self.filepath.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = self.filepath.with_suffix(self.filepath.suffix + ".tmp")
            with tmp_path.open("w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
            os.replace(tmp_path, self.filepath)
        except OSError:
            pass

    def get(self, key: str | None = None, default=None):
        config = self.load()
        if key is None:
            return config
        return config.get(key, default)

    def update(self, new_data: dict) -> None:
        if not isinstance(new_data, dict):
            raise ValueError("Data passed to update() must be a dictionary.")
        config = self.load()
        config.update(new_data)
        self.save(config)


config_handler = ConfigHandler()
