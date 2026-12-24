"""KSProject Studio desktop application package."""

from __future__ import annotations


def main(*args) -> None:
    from .app import main as app_main

    app_main(*args)
