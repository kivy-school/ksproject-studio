"""Read/write project ``.env`` files while preserving comments and unrelated keys."""

from __future__ import annotations

import re
from pathlib import Path

ENV_GROUPS: list[tuple[str, list[tuple[str, str, bool]]]] = [
    (
        "Android Signing & Services",
        [
            ("ONESIGNAL_APP_ID", "OneSignal App ID", False),
            ("KEYSTORE", "Path to release .jks keystore", False),
            ("KEYALIAS", "Key alias name", False),
            ("STOREPASS", "Keystore password", True),
            ("KEYPASS", "Key password (defaults to STOREPASS)", True),
        ],
    ),
    (
        "Windows Code Signing (Authenticode)",
        [
            ("KSP_SIGN_THUMBPRINT", "SHA-1 cert thumbprint", False),
            ("KSP_SIGN_CERT_FILE", "Path to .pfx certificate", False),
            ("KSP_SIGN_SUBJECT_NAME", "Certificate subject name", False),
            ("KSP_SIGN_TIMESTAMP_URL", "Timestamp server URL", False),
        ],
    ),
    (
        "Apple App Store Connect",
        [
            ("ASC_KEY_ID", "API Key ID", False),
            ("ASC_ISSUER_ID", "API Issuer ID", False),
            ("ASC_KEY_PATH", "Path to .p8 private key", False),
        ],
    ),
]

_LINE_RE = re.compile(r"^\s*(#\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")


def _unquote(value: str) -> str:
    val = value.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        return val[1:-1]
    return val


def _format_value(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def load_env(env_path: Path) -> dict[str, str]:
    """Load uncommented ``KEY=VALUE`` pairs from ``env_path``."""
    path = Path(env_path)
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = _LINE_RE.match(line)
        if not match or match.group(1):
            continue
        key = match.group(2)
        values[key] = _unquote(match.group(3))
    return values


def save_env(env_path: Path, updates: dict[str, str]) -> None:
    """Update ``env_path`` with ``updates`` while keeping comments and unknown keys.

    Empty values comment out an existing line (or are skipped if not present).
    """
    path = Path(env_path)
    lines = (
        path.read_text(encoding="utf-8", errors="replace").splitlines()
        if path.is_file()
        else []
    )
    remaining = {k: str(v) for k, v in updates.items()}
    new_lines: list[str] = []

    for line in lines:
        match = _LINE_RE.match(line)
        if match and match.group(2) in remaining:
            key = match.group(2)
            val = remaining.pop(key)
            if val != "":
                new_lines.append(f"{key}={_format_value(val)}")
            else:
                new_lines.append(f'# {key}=""')
        else:
            new_lines.append(line)

    extras = [(k, v) for k, v in remaining.items() if v != ""]
    if extras:
        if new_lines and new_lines[-1].strip():
            new_lines.append("")
        for key, val in extras:
            new_lines.append(f"{key}={_format_value(val)}")

    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(new_lines)
    if text:
        text += "\n"
    path.write_text(text, encoding="utf-8")
