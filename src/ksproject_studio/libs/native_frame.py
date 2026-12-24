"""Cross-platform borderless window frame.

- Windows: Win32/DWM hooks (adapted from NfsBrowser / CarbonInstaller).
- Linux (X11 & Wayland): Kivy/SDL2 ``custom_titlebar`` + 8px border resize cursor
  (matching AwferBoard's ``app_linux.py``).
- macOS: ``custom_titlebar`` via SDL2 with Kivy window controls fallback.
"""

from __future__ import annotations

import ctypes
import platform
import sys
from ctypes import wintypes

from kivy.clock import Clock
from kivy.core.window import Window

_SYSTEM = platform.system()
DEFAULT_TITLEBAR_BORDER = 8

if _SYSTEM == "Windows":
    user32 = ctypes.windll.user32
    dwmapi = ctypes.windll.dwmapi

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class MINMAXINFO(ctypes.Structure):
        _fields_ = [
            ("ptReserved", POINT),
            ("ptMaxSize", POINT),
            ("ptMaxPosition", POINT),
            ("ptMinTrackSize", POINT),
            ("ptMaxTrackSize", POINT),
        ]

    class NCCALCSIZE_PARAMS(ctypes.Structure):
        _fields_ = [("rgrc", wintypes.RECT * 3), ("lppos", ctypes.c_void_p)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    class MARGINS(ctypes.Structure):
        _fields_ = [
            ("cxLeftWidth", ctypes.c_int),
            ("cxRightWidth", ctypes.c_int),
            ("cyTopHeight", ctypes.c_int),
            ("cyBottomHeight", ctypes.c_int),
        ]

    if sys.maxsize > 2**32:
        GetWindowLongPtr = user32.GetWindowLongPtrW
        GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
        GetWindowLongPtr.restype = ctypes.c_void_p

        SetWindowLongPtr = user32.SetWindowLongPtrW
        SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        SetWindowLongPtr.restype = ctypes.c_void_p
    else:
        GetWindowLongPtr = user32.GetWindowLongW
        GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
        GetWindowLongPtr.restype = ctypes.c_void_p

        SetWindowLongPtr = user32.SetWindowLongW
        SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        SetWindowLongPtr.restype = ctypes.c_void_p

    WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    )


class NativeFrame:
    """Provides a borderless resizable window across Windows, Linux, and macOS."""

    def __init__(
        self,
        border_width: int = 5,
        titlebar_border: int = DEFAULT_TITLEBAR_BORDER,
        min_width: int = 1040,
        min_height: int = 640,
    ) -> None:
        self.border_width = border_width
        self.titlebar_border = titlebar_border
        self.min_width = min_width
        self.min_height = min_height
        self.raw_old_ptr = None
        self.old_wndproc = None
        self.wndproc_hook = None
        self._applied = False
        self._hwnd = 0
        self._is_maximized = False
        self._posix_bindings = False
        self._active_cursor = "arrow"

    def get_hwnd(self) -> int:
        if _SYSTEM != "Windows":
            return 0
        try:
            hwnd = Window.get_window_info().window
            if hwnd:
                return int(hwnd)
        except Exception:
            pass
        return int(user32.GetActiveWindow() or 0)

    def detect_cursor(self, x: float, y: float) -> str:
        """Return native SDL system cursor name for 8px border hit zones (AwferBoard pattern)."""
        if self.is_maximized():
            return "arrow"
        w, h = Window.size
        b = self.titlebar_border
        left = x <= b
        right = x >= w - b
        bottom = y <= b
        top = y >= h - b
        if top and left:
            return "size_nwse"
        if top and right:
            return "size_nesw"
        if bottom and left:
            return "size_nesw"
        if bottom and right:
            return "size_nwse"
        if top or bottom:
            return "size_ns"
        if left or right:
            return "size_we"
        return "arrow"

    def is_maximized(self) -> bool:
        if _SYSTEM == "Windows":
            hwnd = self._hwnd or self.get_hwnd()
            return bool(hwnd and user32.IsZoomed(hwnd))
        return self._is_maximized

    def is_minimized(self) -> bool:
        if _SYSTEM == "Windows":
            hwnd = self._hwnd or self.get_hwnd()
            return bool(hwnd and user32.IsIconic(hwnd))
        return False

    def sync_dpi(self, hwnd: int = 0) -> None:
        """Sync Kivy Window.dpi/_density from the real HWND on Windows."""
        if _SYSTEM != "Windows":
            return
        hwnd = hwnd or self.get_hwnd()
        if not hwnd:
            return
        try:
            user32.GetDpiForWindow.argtypes = [wintypes.HWND]
            user32.GetDpiForWindow.restype = wintypes.UINT
            dpi = float(user32.GetDpiForWindow(hwnd) or 0)
            if dpi > 0:
                Window.dpi = dpi
                Window._density = dpi / 96.0
        except Exception:
            pass

    def sync_theme(self, is_dark: bool) -> None:
        if _SYSTEM != "Windows":
            return
        hwnd = self._hwnd or self.get_hwnd()
        if not hwnd:
            return
        try:
            dark_mode = ctypes.c_int(1 if is_dark else 0)
            dwmapi.DwmSetWindowAttribute(
                hwnd, 19, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode)
            )
            dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode)
            )
        except Exception:
            pass

    def show(self, maximized: bool = False) -> None:
        if _SYSTEM == "Windows":
            hwnd = self._hwnd or self.get_hwnd()
            if maximized and hwnd:
                user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
                self.sync_dpi(hwnd)
                Clock.schedule_once(lambda _dt: Window.canvas.ask_update(), 0.05)
                return
            Window.show()
            self.sync_dpi()
            return

        Window.show()
        if maximized:
            Window.maximize()
            self._is_maximized = True

    def drag_window(self) -> None:
        if _SYSTEM != "Windows":
            return
        hwnd = self._hwnd or self.get_hwnd()
        if hwnd:
            user32.ReleaseCapture()
            user32.SendMessageW(hwnd, 0x00A1, 2, 0)

    def minimize(self) -> None:
        if _SYSTEM == "Windows":
            hwnd = self._hwnd or self.get_hwnd()
            if hwnd:
                user32.ShowWindow(hwnd, 6)
                return
        Window.minimize()

    def toggle_maximize(self) -> bool:
        """Toggle maximize/restore and return True if the window is now maximized."""
        if _SYSTEM == "Windows":
            hwnd = self._hwnd or self.get_hwnd()
            if hwnd:
                if user32.IsZoomed(hwnd):
                    user32.ShowWindow(hwnd, 9)
                    Clock.schedule_once(lambda _dt: Window.canvas.ask_update(), 0.05)
                    return False
                user32.ShowWindow(hwnd, 3)
                Clock.schedule_once(lambda _dt: Window.canvas.ask_update(), 0.05)
                return True
        if self._is_maximized:
            Window.restore()
            self._is_maximized = False
            return False
        Window.maximize()
        self._is_maximized = True
        return True

    def apply(self, is_dark: bool = True, header_widget=None, *_args) -> None:
        if self._applied:
            return
        if _SYSTEM == "Windows":
            self._apply_windows(is_dark=is_dark)
        else:
            self._apply_sdl_custom_titlebar(header_widget=header_widget)

    def _apply_windows(self, is_dark: bool = True) -> None:
        hwnd = self.get_hwnd()
        if not hwnd:
            Clock.schedule_once(lambda _dt: self._apply_windows(is_dark=is_dark), 0.05)
            return
        self._applied = True
        self._hwnd = hwnd
        self.sync_dpi(hwnd)

        GWL_STYLE = -16
        WS_CAPTION = 0x00C00000
        WS_THICKFRAME = 0x00040000

        # Preserve initial client dimensions so adding WS_CAPTION|WS_THICKFRAME
        # with WM_NCCALCSIZE=0 does not expand the window by +18/+47 px.
        orig_rect = wintypes.RECT()
        user32.GetClientRect(hwnd, ctypes.byref(orig_rect))
        orig_w = orig_rect.right - orig_rect.left
        orig_h = orig_rect.bottom - orig_rect.top

        style = GetWindowLongPtr(hwnd, GWL_STYLE) or 0
        SetWindowLongPtr(hwnd, GWL_STYLE, style | WS_CAPTION | WS_THICKFRAME)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)

        self.sync_theme(is_dark)
        try:
            border_color = ctypes.c_uint(0xFFFFFFFE)  # DWMWA_COLOR_NONE
            dwmapi.DwmSetWindowAttribute(
                hwnd, 34, ctypes.byref(border_color), ctypes.sizeof(border_color)
            )
            margins = MARGINS(-1, -1, -1, -1)
            dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
        except Exception:
            pass

        GWLP_WNDPROC = -4
        self.raw_old_ptr = GetWindowLongPtr(hwnd, GWLP_WNDPROC)
        self.old_wndproc = WNDPROC(self.raw_old_ptr)

        try:
            user32.GetDpiForWindow.argtypes = [wintypes.HWND]
            user32.GetDpiForWindow.restype = wintypes.UINT
            dpi_scale = (user32.GetDpiForWindow(hwnd) or 96) / 96.0
        except Exception:
            dpi_scale = 1.0

        border_w = max(4, int(round(self.border_width * dpi_scale)))
        min_w = int(round(self.min_width * dpi_scale))
        min_h = int(round(self.min_height * dpi_scale))

        def wndproc(hwnd, msg, wparam, lparam):
            try:
                if msg == 0x0083 and wparam:
                    if user32.IsZoomed(hwnd):
                        params = ctypes.cast(
                            lparam, ctypes.POINTER(NCCALCSIZE_PARAMS)
                        ).contents
                        border_x = user32.GetSystemMetrics(32) + user32.GetSystemMetrics(92)
                        border_y = user32.GetSystemMetrics(33) + user32.GetSystemMetrics(92)
                        params.rgrc[0].left += border_x
                        params.rgrc[0].top += border_y
                        params.rgrc[0].right -= border_x
                        params.rgrc[0].bottom -= border_y
                    return 0

                if msg == 0x0084 and not user32.IsZoomed(hwnd):
                    x = ctypes.c_short(lparam & 0xFFFF).value
                    y = ctypes.c_short((lparam >> 16) & 0xFFFF).value

                    rect = wintypes.RECT()
                    user32.GetWindowRect(hwnd, ctypes.byref(rect))

                    is_left = x < rect.left + border_w
                    is_right = x >= rect.right - border_w
                    is_top = y < rect.top + border_w
                    is_bottom = y >= rect.bottom - border_w

                    if is_top and is_left:
                        return 13
                    if is_top and is_right:
                        return 14
                    if is_bottom and is_left:
                        return 16
                    if is_bottom and is_right:
                        return 17
                    if is_top:
                        return 12
                    if is_bottom:
                        return 15
                    if is_left:
                        return 10
                    if is_right:
                        return 11

                if msg == 0x0024:
                    h_monitor = user32.MonitorFromWindow(hwnd, 2)
                    monitor_info = MONITORINFO()
                    monitor_info.cbSize = ctypes.sizeof(MONITORINFO)
                    user32.GetMonitorInfoW(h_monitor, ctypes.byref(monitor_info))

                    mmi = ctypes.cast(lparam, ctypes.POINTER(MINMAXINFO)).contents
                    mmi.ptMaxSize.x = monitor_info.rcWork.right - monitor_info.rcWork.left
                    mmi.ptMaxSize.y = monitor_info.rcWork.bottom - monitor_info.rcWork.top
                    mmi.ptMaxPosition.x = monitor_info.rcWork.left - monitor_info.rcMonitor.left
                    mmi.ptMaxPosition.y = monitor_info.rcWork.top - monitor_info.rcMonitor.top
                    mmi.ptMinTrackSize.x = min_w
                    mmi.ptMinTrackSize.y = min_h
                    return 0

                if msg == 0x0086 and wparam == 0:
                    return 1
            except Exception:
                pass

            return user32.CallWindowProcW(self.old_wndproc, hwnd, msg, wparam, lparam)

        self.wndproc_hook = WNDPROC(wndproc)
        SetWindowLongPtr(
            hwnd, GWLP_WNDPROC, ctypes.cast(self.wndproc_hook, ctypes.c_void_p)
        )
        if orig_w > 0 and orig_h > 0:
            user32.SetWindowPos(hwnd, 0, 0, 0, orig_w, orig_h, 0x0026)
        else:
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)

    def _apply_sdl_custom_titlebar(self, header_widget=None) -> None:
        """Use Kivy/SDL2 custom_titlebar (matches AwferBoard app_linux.py)."""
        self._applied = True
        if header_widget is not None:
            try:
                Window.set_custom_titlebar(header_widget)
            except Exception:
                pass
        if not self._posix_bindings:
            self._posix_bindings = True
            Window.bind(
                mouse_pos=self._on_posix_mouse_pos,
                on_maximize=self._on_window_maximize,
                on_restore=self._on_window_restore,
            )

    def _on_window_maximize(self, *_args) -> None:
        self._is_maximized = True

    def _on_window_restore(self, *_args) -> None:
        self._is_maximized = False

    def _on_posix_mouse_pos(self, _window, pos) -> None:
        cursor = self.detect_cursor(*pos)
        if cursor != self._active_cursor:
            self._active_cursor = cursor
            try:
                Window.set_system_cursor(cursor)
            except Exception:
                pass

    def restore(self) -> None:
        if self._posix_bindings:
            Window.unbind(
                mouse_pos=self._on_posix_mouse_pos,
                on_maximize=self._on_window_maximize,
                on_restore=self._on_window_restore,
            )
            self._posix_bindings = False
            if self._active_cursor != "arrow":
                self._active_cursor = "arrow"
                try:
                    Window.set_system_cursor("arrow")
                except Exception:
                    pass
        if _SYSTEM == "Windows" and self._applied and self._hwnd and self.raw_old_ptr is not None:
            try:
                SetWindowLongPtr(self._hwnd, -4, self.raw_old_ptr)
            except Exception:
                pass
        self._applied = False
