"""Fetch and cache Android permissions from AOSP with an offline fallback list."""

from __future__ import annotations

import base64
import json
import os
import tempfile
import xml.etree.ElementTree as ET

import requests

COMMON_ANDROID_PERMISSIONS: list[str] = [
    "ACCESS_COARSE_LOCATION",
    "ACCESS_FINE_LOCATION",
    "ACCESS_NETWORK_STATE",
    "ACCESS_WIFI_STATE",
    "BLUETOOTH",
    "BLUETOOTH_ADMIN",
    "BLUETOOTH_CONNECT",
    "BLUETOOTH_SCAN",
    "CAMERA",
    "FOREGROUND_SERVICE",
    "FOREGROUND_SERVICE_CAMERA",
    "FOREGROUND_SERVICE_DATA_SYNC",
    "FOREGROUND_SERVICE_LOCATION",
    "FOREGROUND_SERVICE_MEDIA_PLAYBACK",
    "FOREGROUND_SERVICE_MICROPHONE",
    "INTERNET",
    "MODIFY_AUDIO_SETTINGS",
    "NFC",
    "POST_NOTIFICATIONS",
    "READ_EXTERNAL_STORAGE",
    "READ_MEDIA_AUDIO",
    "READ_MEDIA_IMAGES",
    "READ_MEDIA_VIDEO",
    "RECEIVE_BOOT_COMPLETED",
    "RECORD_AUDIO",
    "REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
    "SCHEDULE_EXACT_ALARM",
    "SYSTEM_ALERT_WINDOW",
    "USE_BIOMETRIC",
    "VIBRATE",
    "WAKE_LOCK",
    "WRITE_EXTERNAL_STORAGE",
]


class AndroidPermissionAPI:
    """Standalone API to fetch and cache Android permissions from AOSP."""

    AOSP_URL = (
        "https://android.googlesource.com/platform/frameworks/base/+/master/"
        "core/res/AndroidManifest.xml?format=TEXT"
    )

    def __init__(
        self,
        cache_filename: str = os.path.join(
            tempfile.gettempdir(), "ksproject_permissions_cache.json"
        ),
    ) -> None:
        self.cache_file = cache_filename

    def get_permissions(self, force_refresh: bool = False) -> list[str]:
        if not force_refresh and os.path.exists(self.cache_file):
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    permissions = json.load(f)
                if isinstance(permissions, list) and permissions:
                    return [str(p) for p in permissions]
            except (json.JSONDecodeError, OSError):
                pass

        try:
            return self._fetch_and_cache()
        except Exception:
            return list(COMMON_ANDROID_PERMISSIONS)

    def _fetch_and_cache(self) -> list[str]:
        response = requests.get(self.AOSP_URL, timeout=10)
        response.raise_for_status()

        xml_content = base64.b64decode(response.text).decode("utf-8")
        root = ET.fromstring(xml_content)
        fetched_perms: set[str] = set()

        for perm in root.findall("permission"):
            name = perm.attrib.get(
                "{http://schemas.android.com/apk/res/android}name"
            )
            if name and name.startswith("android.permission."):
                fetched_perms.add(name.split("android.permission.", 1)[-1])

        all_permissions = sorted(fetched_perms)
        if all_permissions:
            try:
                with open(self.cache_file, "w", encoding="utf-8") as f:
                    json.dump(all_permissions, f)
            except OSError:
                pass
        return all_permissions
