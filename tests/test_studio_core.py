"""Unit tests for KSProject Studio schema, .env store, runner, and permissions API."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import toml

from ksproject_studio.libs.config_handler import ConfigHandler
from ksproject_studio.libs.env_store import load_env, save_env
from ksproject_studio.libs.folder_picker import _build_zenity_filters, _pick_file_linux
from ksproject_studio.libs.native_frame import NativeFrame
from ksproject_studio.libs.fetch_permissions import (
    COMMON_ANDROID_PERMISSIONS,
    AndroidPermissionAPI,
)
from ksproject_studio.libs.project_schema import (
    ProjectConfig,
    ServiceSpec,
    apply_config_to_toml,
    format_include_files_text,
    format_kv_text,
    load_project_dict,
    parse_include_files_text,
    parse_kv_text,
    parse_list_text,
    parse_studio_args,
)
from ksproject_studio.libs.runner import (
    CommandRunner,
    cmd_android_build,
    cmd_android_genkey,
    cmd_android_run,
    cmd_android_sign,
    cmd_android_templates,
    cmd_apple_archive,
    cmd_apple_build,
    cmd_apple_create_action,
    cmd_apple_run,
    cmd_apple_xcode_open,
    cmd_init,
    cmd_windows_build,
    cmd_windows_installer,
    cmd_windows_run,
)


class TestProjectSchema(unittest.TestCase):
    def test_roundtrip_preserves_unrelated_sections_and_omits_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pp = Path(tmp) / "pyproject.toml"
            pp.write_text(
                """[project]
name = "demo-app"
version = "1.2.3"
description = "Cross platform demo"
requires-python = ">=3.13"
dependencies = ["kivy>=2.3.2"]

[build-system]
requires = ["uv_build>=0.11.0"]
build-backend = "uv_build"

[tool.custom]
keep_me = true

[tool.kivy-school]
app_name = "DemoApp"
bootstrap = "kivy"

[tool.kivy-school.android]
package_name = "org.example.demo"
archs = ["arm64-v8a", "x86_64"]
api = 36
min_api = 24
permissions = ["INTERNET"]
include_files = [["gradle/app", ["google-services.json"]]]
meta_data = { "com.example.KEY" = "VAL" }
unknown_android_key = "preserved"

[[tool.kivy-school.android.services]]
name = "SyncSvc"
entrypoint = "demo.services.sync"
foreground = true
foreground_service_type = "dataSync"
start_type = "START_STICKY"

[tool.kivy-school.ios]
bundle_id = "org.example.demo"
minimum_deployment = "15.6"
developer_team = "TEAM123"
frameworks = ["UIKit"]

[tool.kivy-school.macos]
bundle_id = "org.example.demo.mac"
archs = ["arm64"]

[tool.kivy-school.windows]
python_version = "3.13.5"
publisher = "Demo LLC"
require_admin = true
sign_cert_thumbprint = "ABCDEF"
""",
                encoding="utf-8",
            )

            full, cfg = load_project_dict(pp)
            self.assertEqual(cfg.app_name, "DemoApp")
            self.assertTrue(cfg.android.enabled)
            self.assertEqual(cfg.android.archs, ["arm64-v8a", "x86_64"])
            self.assertEqual(cfg.android.services[0].name, "SyncSvc")
            self.assertEqual(cfg.android.include_files, [("gradle/app", ["google-services.json"])])
            self.assertTrue(cfg.ios.enabled)
            self.assertTrue(cfg.macos.enabled)
            self.assertTrue(cfg.windows.enabled)
            self.assertEqual(cfg.windows.publisher, "Demo LLC")
            self.assertEqual(cfg.windows.sign_cert_thumbprint, "ABCDEF")

            # Add a second service and clear sdk_path (must NOT write "None")
            cfg.android.sdk_path = ""
            cfg.android.services.append(
                ServiceSpec(name="BgSvc", entrypoint="demo.services.bg")
            )
            updated = apply_config_to_toml(full, cfg)
            rendered = toml.dumps(updated)
            self.assertNotIn('"None"', rendered)
            self.assertIn("keep_me = true", rendered)
            self.assertIn('unknown_android_key = "preserved"', rendered)
            self.assertEqual(updated["project"]["dependencies"], ["kivy>=2.3.2"])
            self.assertEqual(len(updated["tool"]["kivy-school"]["android"]["services"]), 2)
            # Default timestamp URL is omitted cleanly when unchanged
            self.assertNotIn("sign_timestamp_url", updated["tool"]["kivy-school"]["windows"])

    def test_text_parsers_and_formatters(self) -> None:
        self.assertEqual(parse_list_text("a, b\nc\na\n"), ["a", "b", "c"])
        inc = parse_include_files_text("data = a.txt, b.txt\n# comment\ngradle/app = gs.json")
        self.assertEqual(inc, [("data", ["a.txt", "b.txt"]), ("gradle/app", ["gs.json"])])
        self.assertEqual(
            format_include_files_text(inc),
            "data = a.txt, b.txt\ngradle/app = gs.json",
        )
        kv = parse_kv_text("flag = true\ncount = 42\nratio = 1.5\nname = Hello=World")
        self.assertEqual(kv, {"flag": True, "count": 42, "ratio": 1.5, "name": "Hello=World"})
        self.assertIn("flag = true", format_kv_text(kv))

    def test_parse_studio_args(self) -> None:
        ns = parse_studio_args(["some/project"])
        self.assertEqual(ns.project, "some/project")
        ns_empty = parse_studio_args([])
        self.assertIsNone(ns_empty.project)


class TestEnvStore(unittest.TestCase):
    def test_save_and_load_preserves_comments_and_unknown_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                '# header comment\nCUSTOM_KEY="keep"\n# KSP_SIGN_THUMBPRINT=""\nKEYSTORE="old.jks"\n',
                encoding="utf-8",
            )
            save_env(
                env_path,
                {
                    "KSP_SIGN_THUMBPRINT": "DEADBEEF",
                    "KEYSTORE": "",
                    "ASC_KEY_ID": "ABC123",
                },
            )
            raw = env_path.read_text(encoding="utf-8")
            self.assertIn("# header comment", raw)
            self.assertIn('CUSTOM_KEY="keep"', raw)
            self.assertIn('KSP_SIGN_THUMBPRINT="DEADBEEF"', raw)
            self.assertIn('# KEYSTORE=""', raw)
            self.assertIn('ASC_KEY_ID="ABC123"', raw)

            loaded = load_env(env_path)
            self.assertEqual(
                loaded,
                {
                    "CUSTOM_KEY": "keep",
                    "KSP_SIGN_THUMBPRINT": "DEADBEEF",
                    "ASC_KEY_ID": "ABC123",
                },
            )


class TestCommandBuildersAndRunner(unittest.TestCase):
    def test_command_builders(self) -> None:
        self.assertEqual(cmd_init(Path("app"), "MyApp"), ["init", "app", "--name", "MyApp"])
        self.assertEqual(
            cmd_android_build("release", "bundle", clean=True),
            ["android", "build", "release", "--bundle", "--clean"],
        )
        self.assertEqual(cmd_android_templates(True), ["android", "generate-templates", "--force"])
        self.assertEqual(
            cmd_android_sign("release", bundle=True, keystore="k.jks", keyalias="a"),
            ["android", "sign", "--variant", "release", "--bundle", "--keystore", "k.jks", "--keyalias", "a"],
        )
        self.assertEqual(
            cmd_android_genkey("k.jks", "pw", "a", dname="CN=App"),
            ["android", "genkey", "--out", "k.jks", "--storepass", "pw", "--keyalias", "a", "--dname", "CN=App"],
        )
        self.assertEqual(
            cmd_android_run("Pixel_8", "debug", by_name=True),
            ["android", "run", "--name", "Pixel_8", "--variant", "debug"],
        )
        self.assertEqual(cmd_apple_build("sim", "debug"), ["apple", "sim", "build", "debug"])
        self.assertEqual(
            cmd_apple_archive("ios", upload=True, app_version="1.2.3", build_number="9"),
            ["apple", "ios", "archive", "release", "--upload", "--app-version", "1.2.3", "--build-number", "9"],
        )
        self.assertEqual(cmd_apple_create_action("macos"), ["apple", "macos", "create-action"])
        self.assertEqual(cmd_apple_run("macos"), ["apple", "macos", "run"])
        self.assertEqual(cmd_apple_xcode_open(), ["apple", "xcode", "open"])
        self.assertEqual(
            cmd_windows_build("release", "payload", clean=True),
            ["windows", "build", "release", "--format", "payload", "--clean"],
        )
        self.assertEqual(
            cmd_windows_installer("release", installer_path="C:/CI", clean=True),
            ["windows", "installer", "release", "--installer-path", "C:/CI", "--clean"],
        )
        self.assertEqual(cmd_windows_run(), ["windows", "run"])

    def test_runner_streams_lines_and_redacts_passwords(self) -> None:
        runner = CommandRunner()
        lines: list[str] = []
        done: list[tuple[int, float]] = []
        import threading

        evt = threading.Event()

        def _done(code: int, elapsed: float) -> None:
            done.append((code, elapsed))
            evt.set()

        started = runner.start(
            [sys.executable, "-c", "print('hello studio')", "--storepass", "secret123"],
            cwd=Path.cwd(),
            on_line=lines.append,
            on_done=_done,
            use_prefix=False,
        )
        self.assertTrue(started)
        self.assertTrue(evt.wait(timeout=5.0))
        self.assertEqual(done[0][0], 0)
        self.assertIn("hello studio", lines)
        self.assertNotIn("secret123", lines[0])
        self.assertIn("***", lines[0])


class TestConfigHandler(unittest.TestCase):
    def test_roundtrip_and_corrupt_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "studio" / "config.json"
            handler = ConfigHandler(cfg_path)
            self.assertEqual(handler.get("window_width", 1200), 1200)
            handler.update({"window_width": 1440, "window_height": 900, "window_maximized": True})
            self.assertEqual(handler.get("window_width"), 1440)
            self.assertTrue(handler.get("window_maximized"))
            handler.update({"theme": "White"})
            self.assertEqual(handler.get("window_height"), 900)
            self.assertEqual(handler.get("theme"), "White")
            cfg_path.write_text("{corrupt", encoding="utf-8")
            self.assertEqual(handler.get("window_width", 1200), 1200)


class TestNativeFrameCrossPlatform(unittest.TestCase):
    def test_linux_custom_titlebar_and_resize_cursors(self) -> None:
        frame = NativeFrame(border_width=5, titlebar_border=8, min_width=1040, min_height=640)
        header = mock.MagicMock()
        with (
            mock.patch("ksproject_studio.libs.native_frame.Window") as fake_win,
            mock.patch("ksproject_studio.libs.native_frame._SYSTEM", "Linux"),
        ):
            fake_win.size = (1200, 720)
            self.assertEqual(frame.detect_cursor(2, 718), "size_nwse")
            self.assertEqual(frame.detect_cursor(1198, 718), "size_nesw")
            self.assertEqual(frame.detect_cursor(2, 2), "size_nesw")
            self.assertEqual(frame.detect_cursor(1198, 2), "size_nwse")
            self.assertEqual(frame.detect_cursor(600, 2), "size_ns")
            self.assertEqual(frame.detect_cursor(600, 718), "size_ns")
            self.assertEqual(frame.detect_cursor(2, 360), "size_we")
            self.assertEqual(frame.detect_cursor(1198, 360), "size_we")
            self.assertEqual(frame.detect_cursor(600, 360), "arrow")

            frame.apply(header_widget=header)
            fake_win.set_custom_titlebar.assert_called_once_with(header)

            self.assertTrue(frame.toggle_maximize())
            fake_win.maximize.assert_called_once()
            self.assertTrue(frame.is_maximized())
            self.assertEqual(frame.detect_cursor(2, 2), "arrow")
            self.assertFalse(frame.toggle_maximize())
            fake_win.restore.assert_called_once()
            frame.restore()


class TestLinuxFilePicker(unittest.TestCase):
    def test_zenity_filters_and_dispatch(self) -> None:
        args = _build_zenity_filters({"Images": ["*.png", "*.jpg"]})
        self.assertEqual(
            args,
            ["--file-filter", "Images | *.png *.jpg", "--file-filter", "All files | *"],
        )
        with (
            mock.patch("ksproject_studio.libs.folder_picker.shutil.which", side_effect=lambda name: "/usr/bin/zenity" if name == "zenity" else None),
            mock.patch("ksproject_studio.libs.folder_picker._run_dialog_cmd", return_value="/tmp/icon.png") as run_cmd,
        ):
            picked = _pick_file_linux("Pick icon", "/tmp", {"Images": ["*.png"]})
            self.assertEqual(picked, "/tmp/icon.png")
            self.assertIn("zenity", run_cmd.call_args[0][0])


class TestPermissionsFallback(unittest.TestCase):
    def test_offline_fallback_returns_common_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            api = AndroidPermissionAPI(cache_filename=str(Path(tmp) / "missing.json"))
            with mock.patch("ksproject_studio.libs.fetch_permissions.requests.get", side_effect=OSError("offline")):
                perms = api.get_permissions(force_refresh=True)
            self.assertEqual(perms, COMMON_ANDROID_PERMISSIONS)
            self.assertIn("INTERNET", perms)


if __name__ == "__main__":
    unittest.main()
