"""Async CLI runner and command builders for every ``ksproject`` subcommand."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable


def resolve_ksproject_cmd(project_dir: Path | None = None) -> list[str]:
    """Locate the best executable prefix to invoke ``ksproject``."""
    if project_dir is not None:
        base = Path(project_dir)
        for rel in (
            Path(".venv") / "Scripts" / "ksproject.exe",
            Path(".venv") / "bin" / "ksproject",
        ):
            candidate = base / rel
            if candidate.is_file():
                return [str(candidate)]

    global_bin = shutil.which("ksproject")
    if global_bin:
        return [global_bin]

    uv = shutil.which("uv")
    if uv:
        return [uv, "run", "ksproject"]

    return ["ksproject"]


# ----------------------------------------------------------------------
# Command builders (args appended after resolve_ksproject_cmd())
# ----------------------------------------------------------------------


def cmd_init(target_dir: Path, app_name: str | None = None) -> list[str]:
    args = ["init", str(target_dir)]
    if app_name:
        args.extend(["--name", app_name])
    return args


def cmd_android_build(
    variant: str = "debug", fmt: str = "apk", clean: bool = False
) -> list[str]:
    args = ["android", "build", variant]
    if fmt == "bundle":
        args.append("--bundle")
    elif fmt == "aar":
        args.append("--aar")
    if clean:
        args.append("--clean")
    return args


def cmd_android_templates(force: bool = False) -> list[str]:
    args = ["android", "generate-templates"]
    if force:
        args.append("--force")
    return args


def cmd_android_sign(
    variant: str = "release",
    bundle: bool = False,
    keystore: str | None = None,
    storepass: str | None = None,
    keyalias: str | None = None,
    keypass: str | None = None,
) -> list[str]:
    args = ["android", "sign", "--variant", variant]
    args.append("--bundle" if bundle else "--apk")
    if keystore:
        args.extend(["--keystore", keystore])
    if storepass:
        args.extend(["--storepass", storepass])
    if keyalias:
        args.extend(["--keyalias", keyalias])
    if keypass:
        args.extend(["--keypass", keypass])
    return args


def cmd_android_genkey(
    out: str,
    storepass: str,
    keyalias: str,
    keypass: str | None = None,
    dname: str | None = None,
) -> list[str]:
    args = [
        "android",
        "genkey",
        "--out",
        out,
        "--storepass",
        storepass,
        "--keyalias",
        keyalias,
    ]
    if keypass:
        args.extend(["--keypass", keypass])
    if dname:
        args.extend(["--dname", dname])
    return args


def cmd_android_create_action() -> list[str]:
    return ["android", "create-action"]


def cmd_android_get_path(tool: str) -> list[str]:
    return ["android", "get-path", tool]


def cmd_android_devices() -> list[str]:
    return ["android", "devices"]


def cmd_android_run(
    target: str, variant: str = "debug", by_name: bool = False
) -> list[str]:
    flag = "--name" if by_name else "--uuid"
    return ["android", "run", flag, target, "--variant", variant]


def cmd_apple_build(platform: str, variant: str = "debug") -> list[str]:
    return ["apple", platform, "build", variant]


def cmd_apple_archive(
    platform: str,
    variant: str = "release",
    upload: bool = False,
    app_version: str | None = None,
    build_number: str | None = None,
    asc_key_id: str | None = None,
    asc_issuer_id: str | None = None,
    asc_key_path: str | None = None,
) -> list[str]:
    args = ["apple", platform, "archive", variant]
    if upload:
        args.append("--upload")
    if app_version:
        args.extend(["--app-version", app_version])
    if build_number:
        args.extend(["--build-number", build_number])
    if asc_key_id:
        args.extend(["--asc-key-id", asc_key_id])
    if asc_issuer_id:
        args.extend(["--asc-issuer-id", asc_issuer_id])
    if asc_key_path:
        args.extend(["--asc-key-path", asc_key_path])
    return args


def cmd_apple_create_action(platform: str) -> list[str]:
    return ["apple", platform, "create-action"]


def cmd_apple_devices(platform: str = "ios") -> list[str]:
    return ["apple", platform, "devices"]


def cmd_apple_run(
    platform: str, target: str | None = None, by_name: bool = False
) -> list[str]:
    if platform == "macos":
        return ["apple", "macos", "run"]
    flag = "--name" if by_name else "--uuid"
    return ["apple", platform, "run", flag, target or ""]


def cmd_apple_xcode_open() -> list[str]:
    return ["apple", "xcode", "open"]


def cmd_windows_build(
    variant: str = "release", fmt: str = "standalone", clean: bool = False
) -> list[str]:
    args = ["windows", "build", variant, "--format", fmt]
    if clean:
        args.append("--clean")
    return args


def cmd_windows_installer(
    variant: str = "release",
    installer_path: str | None = None,
    clean: bool = False,
) -> list[str]:
    args = ["windows", "installer", variant]
    if installer_path:
        args.extend(["--installer-path", installer_path])
    if clean:
        args.append("--clean")
    return args


def cmd_windows_run() -> list[str]:
    return ["windows", "run"]


class CommandRunner:
    """Runs one ``ksproject`` subprocess at a time with live output streaming."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._thread: threading.Thread | None = None
        self.running = False

    def start(
        self,
        args: list[str],
        cwd: Path,
        *,
        on_line: Callable[[str], None] | None = None,
        on_done: Callable[[int, float], None] | None = None,
        extra_env: dict[str, str] | None = None,
        use_prefix: bool = True,
    ) -> bool:
        with self._lock:
            if self.running:
                return False
            self.running = True

        full_cmd = (
            resolve_ksproject_cmd(cwd) + list(args) if use_prefix else list(args)
        )
        env = os.environ.copy()
        if extra_env:
            for k, v in extra_env.items():
                if v != "":
                    env[k] = v

        def _redact_cmd(parts: list[str]) -> str:
            out: list[str] = []
            hide_next = False
            for p in parts:
                if hide_next:
                    out.append("***")
                    hide_next = False
                else:
                    out.append(p)
                    if p in ("--storepass", "--keypass"):
                        hide_next = True
            return " ".join(out)

        def _worker() -> None:
            start = time.monotonic()
            exit_code = -1
            creationflags = 0x08000000 if sys.platform == "win32" else 0
            try:
                if on_line:
                    on_line(f"$ {_redact_cmd(full_cmd)}")
                proc = subprocess.Popen(
                    full_cmd,
                    cwd=str(cwd),
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    errors="replace",
                    creationflags=creationflags,
                )
                with self._lock:
                    self._proc = proc
                if proc.stdout is not None:
                    with proc.stdout:
                        for raw in proc.stdout:
                            line = raw.rstrip("\r\n")
                            if on_line:
                                on_line(line)
                exit_code = proc.wait()
            except FileNotFoundError as exc:
                if on_line:
                    on_line(f"[error] Command not found: {exc}")
                exit_code = 127
            except Exception as exc:
                if on_line:
                    on_line(f"[error] {exc}")
                exit_code = 1
            finally:
                elapsed = time.monotonic() - start
                with self._lock:
                    self._proc = None
                    self.running = False
                if on_done:
                    on_done(exit_code, elapsed)

        self._thread = threading.Thread(
            target=_worker, name="ksproject-studio-runner", daemon=True
        )
        self._thread.start()
        return True

    def cancel(self) -> None:
        with self._lock:
            proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except OSError:
                pass
