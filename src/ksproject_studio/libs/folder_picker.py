"""Cross-platform native folder and file picker helpers (no PyGObject or tkinter required)."""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Callable

_SYSTEM = platform.system()


def _pick_dir_windows(
    title: str, initial_dir: str = "", hwnd_owner: int | None = None
) -> str | None:
    from ctypes import wintypes

    class BROWSEINFOW(ctypes.Structure):
        _fields_ = [
            ("hwndOwner", wintypes.HWND),
            ("pidlRoot", ctypes.c_void_p),
            ("pszDisplayName", wintypes.LPWSTR),
            ("lpszTitle", wintypes.LPCWSTR),
            ("ulFlags", wintypes.UINT),
            ("lpfn", ctypes.c_void_p),
            ("lParam", ctypes.LPARAM),
            ("iImage", ctypes.c_int),
        ]

    BFFM_INITIALIZED = 1
    BFFM_SETSELECTIONW = 0x0400 + 103
    BIF_RETURNONLYFSDIRS = 0x00000001
    BIF_USENEWUI = 0x00000050
    COINIT_APARTMENTTHREADED = 0x2

    shell32 = ctypes.windll.shell32
    ole32 = ctypes.windll.ole32
    user32 = ctypes.windll.user32

    shell32.SHBrowseForFolderW.argtypes = [ctypes.POINTER(BROWSEINFOW)]
    shell32.SHBrowseForFolderW.restype = ctypes.c_void_p
    shell32.SHGetPathFromIDListW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR]
    shell32.SHGetPathFromIDListW.restype = wintypes.BOOL
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    ole32.CoInitializeEx.restype = ctypes.c_long
    user32.SendMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]

    hr = ole32.CoInitializeEx(None, COINIT_APARTMENTTHREADED)
    com_init = hr in (0, 1)
    try:
        display_buf = ctypes.create_unicode_buffer(260)
        init_buf = None
        cb = None
        bi = BROWSEINFOW()
        bi.hwndOwner = hwnd_owner
        bi.pszDisplayName = ctypes.cast(display_buf, wintypes.LPWSTR)
        bi.lpszTitle = title
        bi.ulFlags = BIF_RETURNONLYFSDIRS | BIF_USENEWUI

        if initial_dir and Path(initial_dir).is_dir():
            init_buf = ctypes.create_unicode_buffer(initial_dir)
            BFFCALLBACK = ctypes.WINFUNCTYPE(
                ctypes.c_int,
                wintypes.HWND,
                wintypes.UINT,
                wintypes.LPARAM,
                wintypes.LPARAM,
            )

            def _callback(hwnd, msg, _lparam, data):
                if msg == BFFM_INITIALIZED and data:
                    user32.SendMessageW(hwnd, BFFM_SETSELECTIONW, 1, data)
                return 0

            cb = BFFCALLBACK(_callback)
            bi.lpfn = ctypes.cast(cb, ctypes.c_void_p)
            bi.lParam = ctypes.cast(init_buf, ctypes.c_void_p).value

        pidl = shell32.SHBrowseForFolderW(ctypes.byref(bi))
        if not pidl:
            return None
        try:
            path_buf = ctypes.create_unicode_buffer(32768)
            if shell32.SHGetPathFromIDListW(pidl, path_buf):
                return path_buf.value or None
            return None
        finally:
            ole32.CoTaskMemFree(pidl)
    finally:
        if com_init:
            ole32.CoUninitialize()


def _pick_file_windows(
    title: str,
    initial_dir: str = "",
    filters: dict[str, list[str]] | None = None,
    hwnd_owner: int | None = None,
) -> str | None:
    from ctypes import wintypes

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD),
            ("hwndOwner", wintypes.HWND),
            ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", wintypes.LPCWSTR),
            ("lpstrCustomFilter", wintypes.LPWSTR),
            ("nMaxCustFilter", wintypes.DWORD),
            ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", wintypes.LPWSTR),
            ("nMaxFile", wintypes.DWORD),
            ("lpstrFileTitle", wintypes.LPWSTR),
            ("nMaxFileTitle", wintypes.DWORD),
            ("lpstrInitialDir", wintypes.LPCWSTR),
            ("lpstrTitle", wintypes.LPCWSTR),
            ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD),
            ("nFileExtension", wintypes.WORD),
            ("lpstrDefExt", wintypes.LPCWSTR),
            ("lCustData", wintypes.LPARAM),
            ("lpfnHook", ctypes.c_void_p),
            ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", ctypes.c_void_p),
            ("dwReserved", wintypes.DWORD),
            ("FlagsEx", wintypes.DWORD),
        ]

    OFN_FILEMUSTEXIST = 0x00001000
    OFN_PATHMUSTEXIST = 0x00000800
    OFN_NOCHANGEDIR = 0x00000008

    comdlg32 = ctypes.windll.comdlg32
    comdlg32.GetOpenFileNameW.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
    comdlg32.GetOpenFileNameW.restype = wintypes.BOOL

    file_buf = ctypes.create_unicode_buffer(32768)
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(OPENFILENAMEW)
    ofn.hwndOwner = hwnd_owner
    ofn.lpstrFile = ctypes.cast(file_buf, wintypes.LPWSTR)
    ofn.nMaxFile = len(file_buf)
    ofn.lpstrTitle = title
    ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR

    filter_parts: list[str] = []
    if filters:
        for label, patterns in filters.items():
            if patterns:
                filter_parts.append(label)
                filter_parts.append(";".join(patterns))
    filter_parts.extend(["All files", "*.*"])
    filter_buf = ctypes.create_unicode_buffer("\0".join(filter_parts) + "\0\0")
    ofn.lpstrFilter = ctypes.cast(filter_buf, wintypes.LPWSTR)
    ofn.nFilterIndex = 1

    if initial_dir and Path(initial_dir).is_dir():
        ofn.lpstrInitialDir = initial_dir

    if comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
        return file_buf.value or None
    return None


def _run_dialog_cmd(cmd: list[str]) -> str | None:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except OSError:
        return None
    if proc.returncode != 0:
        return None
    out = proc.stdout.strip()
    return out or None


def _build_zenity_filters(filters: dict[str, list[str]] | None) -> list[str]:
    args: list[str] = []
    if not filters:
        return args
    for label, patterns in filters.items():
        if patterns:
            args.extend(["--file-filter", f"{label} | {' '.join(patterns)}"])
    args.extend(["--file-filter", "All files | *"])
    return args


def _pick_dir_linux(title: str, initial_dir: str = "") -> str | None:
    start = initial_dir if initial_dir and Path(initial_dir).is_dir() else os.path.expanduser("~")
    if shutil.which("zenity"):
        cmd = [
            "zenity",
            "--file-selection",
            "--directory",
            f"--title={title}",
            f"--filename={start.rstrip(os.sep)}{os.sep}",
        ]
        return _run_dialog_cmd(cmd)
    if shutil.which("kdialog"):
        return _run_dialog_cmd(["kdialog", "--getexistingdirectory", start, "--title", title])
    return _pick_dir_tk(title, start)


def _pick_file_linux(
    title: str, initial_dir: str = "", filters: dict[str, list[str]] | None = None
) -> str | None:
    start = initial_dir if initial_dir and Path(initial_dir).is_dir() else os.path.expanduser("~")
    if shutil.which("zenity"):
        cmd = [
            "zenity",
            "--file-selection",
            f"--title={title}",
            f"--filename={start.rstrip(os.sep)}{os.sep}",
            *_build_zenity_filters(filters),
        ]
        return _run_dialog_cmd(cmd)
    if shutil.which("kdialog"):
        filter_str = ""
        if filters:
            parts = [f"{' '.join(pats)}|{label}" for label, pats in filters.items() if pats]
            filter_str = "\n".join(parts)
        cmd = ["kdialog", "--getopenfilename", start, filter_str, "--title", title]
        return _run_dialog_cmd(cmd)
    return _pick_file_tk(title, start, filters)


def _pick_dir_macos(title: str, initial_dir: str = "") -> str | None:
    start = initial_dir if initial_dir and Path(initial_dir).is_dir() else os.path.expanduser("~")
    if shutil.which("osascript"):
        escaped_title = title.replace('"', '\\"')
        escaped_dir = start.replace('"', '\\"')
        script = f'POSIX path of (choose folder with prompt "{escaped_title}" default location POSIX file "{escaped_dir}")'
        return _run_dialog_cmd(["osascript", "-e", script])
    return _pick_dir_tk(title, start)


def _pick_file_macos(
    title: str, initial_dir: str = "", filters: dict[str, list[str]] | None = None
) -> str | None:
    start = initial_dir if initial_dir and Path(initial_dir).is_dir() else os.path.expanduser("~")
    if shutil.which("osascript"):
        escaped_title = title.replace('"', '\\"')
        escaped_dir = start.replace('"', '\\"')
        script = f'POSIX path of (choose file with prompt "{escaped_title}" default location POSIX file "{escaped_dir}")'
        return _run_dialog_cmd(["osascript", "-e", script])
    return _pick_file_tk(title, start, filters)


def _pick_dir_tk(title: str, initial_dir: str = "") -> str | None:
    import tkinter as tk
    from tkinter import filedialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return (
            filedialog.askdirectory(
                title=title, initialdir=initial_dir or os.path.expanduser("~")
            )
            or None
        )
    finally:
        root.destroy()


def _pick_file_tk(
    title: str, initial_dir: str = "", filters: dict[str, list[str]] | None = None
) -> str | None:
    import tkinter as tk
    from tkinter import filedialog

    filetypes: list[tuple[str, str]] = []
    if filters:
        for label, patterns in filters.items():
            if patterns:
                filetypes.append((label, " ".join(patterns)))
    filetypes.append(("All files", "*.*"))

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        return (
            filedialog.askopenfilename(
                title=title,
                initialdir=initial_dir or os.path.expanduser("~"),
                filetypes=filetypes,
            )
            or None
        )
    finally:
        root.destroy()


def pick_directory_async(
    title: str,
    initial_dir: str,
    on_selected: Callable[[str], None],
    on_error: Callable[[Exception], None] | None = None,
) -> None:
    """Open a directory chooser on a background thread."""
    hwnd_owner = None
    if _SYSTEM == "Windows":
        try:
            hwnd_owner = ctypes.windll.user32.GetActiveWindow()
        except Exception:
            hwnd_owner = None

    def _worker() -> None:
        chosen: str | None = None
        err: Exception | None = None
        try:
            if _SYSTEM == "Windows":
                chosen = _pick_dir_windows(title, initial_dir, hwnd_owner=hwnd_owner)
            elif _SYSTEM == "Linux":
                chosen = _pick_dir_linux(title, initial_dir)
            elif _SYSTEM == "Darwin":
                chosen = _pick_dir_macos(title, initial_dir)
            else:
                chosen = _pick_dir_tk(title, initial_dir)
        except Exception as exc:
            err = exc

        if err is not None:
            if on_error:
                on_error(err)
        elif chosen:
            on_selected(chosen)

    threading.Thread(target=_worker, daemon=True).start()


def pick_file_async(
    title: str,
    initial_dir: str,
    filters: dict[str, list[str]] | None,
    on_selected: Callable[[str], None],
    on_error: Callable[[Exception], None] | None = None,
) -> None:
    """Open a file chooser on a background thread (no PyGObject required on Linux)."""
    hwnd_owner = None
    if _SYSTEM == "Windows":
        try:
            hwnd_owner = ctypes.windll.user32.GetActiveWindow()
        except Exception:
            hwnd_owner = None

    def _worker() -> None:
        chosen: str | None = None
        err: Exception | None = None
        try:
            if _SYSTEM == "Windows":
                chosen = _pick_file_windows(
                    title, initial_dir, filters=filters, hwnd_owner=hwnd_owner
                )
            elif _SYSTEM == "Linux":
                chosen = _pick_file_linux(title, initial_dir, filters=filters)
            elif _SYSTEM == "Darwin":
                chosen = _pick_file_macos(title, initial_dir, filters=filters)
            else:
                chosen = _pick_file_tk(title, initial_dir, filters=filters)
        except Exception as exc:
            err = exc

        if err is not None:
            if on_error:
                on_error(err)
        elif chosen:
            on_selected(chosen)

    threading.Thread(target=_worker, daemon=True).start()
