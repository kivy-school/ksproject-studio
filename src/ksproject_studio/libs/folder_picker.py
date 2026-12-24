"""Cross-platform native folder/file picker helpers (no tkinter needed on Windows)."""

from __future__ import annotations

import ctypes
import os
import platform
import threading
from pathlib import Path
from typing import Callable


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
            ("lParam", wintypes.LPARAM),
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
    shell32.SHGetPathFromIDListW.restype = ctypes.c_bool if hasattr(wintypes, "c_bool") else wintypes.BOOL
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


def pick_directory_async(
    title: str,
    initial_dir: str,
    on_selected: Callable[[str], None],
    on_error: Callable[[Exception], None] | None = None,
) -> None:
    """Open a directory chooser on a background thread."""
    hwnd_owner = None
    if platform.system() == "Windows":
        try:
            hwnd_owner = ctypes.windll.user32.GetActiveWindow()
        except Exception:
            hwnd_owner = None

    def _worker() -> None:
        chosen: str | None = None
        err: Exception | None = None
        try:
            if platform.system() == "Windows":
                chosen = _pick_dir_windows(title, initial_dir, hwnd_owner=hwnd_owner)
            else:
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                chosen = (
                    filedialog.askdirectory(
                        title=title, initialdir=initial_dir or os.path.expanduser("~")
                    )
                    or None
                )
                root.destroy()
        except Exception as exc:
            err = exc

        if err is not None:
            if on_error:
                on_error(err)
        elif chosen:
            on_selected(chosen)

    threading.Thread(target=_worker, daemon=True).start()
