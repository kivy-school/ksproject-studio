"""Cross-platform borderless window frame (Windows Win32/DWM, Linux X11/Wayland, macOS)."""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import platform
import sys
from ctypes import wintypes

from kivy.clock import Clock
from kivy.core.window import Window

_SYSTEM = platform.system()

# ---------------------------------------------------------------------------
# Windows Win32 / DWM structures & bindings
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Linux X11 / EWMH structures (_NET_WM_MOVERESIZE & _NET_WM_STATE)
# ---------------------------------------------------------------------------
_NET_WM_MOVERESIZE_SIZE_TOPLEFT = 0
_NET_WM_MOVERESIZE_SIZE_TOP = 1
_NET_WM_MOVERESIZE_SIZE_TOPRIGHT = 2
_NET_WM_MOVERESIZE_SIZE_RIGHT = 3
_NET_WM_MOVERESIZE_SIZE_BOTTOMRIGHT = 4
_NET_WM_MOVERESIZE_SIZE_BOTTOM = 5
_NET_WM_MOVERESIZE_SIZE_BOTTOMLEFT = 6
_NET_WM_MOVERESIZE_SIZE_LEFT = 7
_NET_WM_MOVERESIZE_MOVE = 8

_NET_WM_STATE_REMOVE = 0
_NET_WM_STATE_ADD = 1
_NET_WM_STATE_TOGGLE = 2

_X11_CLIENT_MESSAGE = 33
_X11_SUBSTRUCTURE_REDIRECT_MASK = 1 << 20
_X11_SUBSTRUCTURE_NOTIFY_MASK = 1 << 19
_X11_PROPERTY_EVENT_MASK = _X11_SUBSTRUCTURE_REDIRECT_MASK | _X11_SUBSTRUCTURE_NOTIFY_MASK
_XA_ATOM = 4

# Edge name -> (EWMH direction, Kivy system cursor name)
_EDGE_INFO = {
    "top_left": (_NET_WM_MOVERESIZE_SIZE_TOPLEFT, "size_nwse"),
    "top_right": (_NET_WM_MOVERESIZE_SIZE_TOPRIGHT, "size_nesw"),
    "bottom_left": (_NET_WM_MOVERESIZE_SIZE_BOTTOMLEFT, "size_nesw"),
    "bottom_right": (_NET_WM_MOVERESIZE_SIZE_BOTTOMRIGHT, "size_nwse"),
    "top": (_NET_WM_MOVERESIZE_SIZE_TOP, "size_ns"),
    "bottom": (_NET_WM_MOVERESIZE_SIZE_BOTTOM, "size_ns"),
    "left": (_NET_WM_MOVERESIZE_SIZE_LEFT, "size_we"),
    "right": (_NET_WM_MOVERESIZE_SIZE_RIGHT, "size_we"),
}


class _XClientMessageEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("window", ctypes.c_ulong),
        ("message_type", ctypes.c_ulong),
        ("format", ctypes.c_int),
        ("data", ctypes.c_long * 5),
    ]


class _XEvent(ctypes.Union):
    _fields_ = [
        ("type", ctypes.c_int),
        ("xclient", _XClientMessageEvent),
        ("pad", ctypes.c_long * 24),
    ]


class _X11Helper:
    """Safe ctypes wrapper around libX11 with explicit 64-bit argtypes/restypes."""

    def __init__(self) -> None:
        self.lib = None
        self.display = None
        self.root = 0
        self._atoms: dict[bytes, int] = {}

    def open(self) -> bool:
        if self.display:
            return True
        if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland" and not os.environ.get("DISPLAY"):
            return False
        if not os.environ.get("DISPLAY"):
            return False
        lib_name = ctypes.util.find_library("X11") or "libX11.so.6"
        try:
            lib = ctypes.cdll.LoadLibrary(lib_name)
        except OSError:
            return False

        lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
        lib.XOpenDisplay.restype = ctypes.c_void_p
        lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
        lib.XCloseDisplay.restype = ctypes.c_int
        lib.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        lib.XDefaultRootWindow.restype = ctypes.c_ulong
        lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        lib.XInternAtom.restype = ctypes.c_ulong
        lib.XUngrabPointer.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        lib.XUngrabPointer.restype = ctypes.c_int
        lib.XFlush.argtypes = [ctypes.c_void_p]
        lib.XFlush.restype = ctypes.c_int
        lib.XSendEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_long,
            ctypes.POINTER(_XEvent),
        ]
        lib.XSendEvent.restype = ctypes.c_int
        lib.XQueryPointer.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_uint),
        ]
        lib.XQueryPointer.restype = ctypes.c_int
        lib.XGetWindowProperty.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_long,
            ctypes.c_long,
            ctypes.c_int,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        lib.XGetWindowProperty.restype = ctypes.c_int
        lib.XFree.argtypes = [ctypes.c_void_p]
        lib.XFree.restype = ctypes.c_int

        display = lib.XOpenDisplay(None)
        if not display:
            return False
        self.lib = lib
        self.display = display
        self.root = int(lib.XDefaultRootWindow(display))
        return True

    def close(self) -> None:
        if self.lib and self.display:
            try:
                self.lib.XCloseDisplay(self.display)
            except Exception:
                pass
        self.display = None
        self.root = 0
        self._atoms.clear()

    def atom(self, name: bytes) -> int:
        if not self.lib or not self.display:
            return 0
        if name not in self._atoms:
            self._atoms[name] = int(self.lib.XInternAtom(self.display, name, 0))
        return self._atoms[name]

    def query_root_pointer(self) -> tuple[int, int] | None:
        if not self.lib or not self.display or not self.root:
            return None
        root_ret = ctypes.c_ulong()
        child_ret = ctypes.c_ulong()
        root_x = ctypes.c_int()
        root_y = ctypes.c_int()
        win_x = ctypes.c_int()
        win_y = ctypes.c_int()
        mask = ctypes.c_uint()
        ok = self.lib.XQueryPointer(
            self.display,
            self.root,
            ctypes.byref(root_ret),
            ctypes.byref(child_ret),
            ctypes.byref(root_x),
            ctypes.byref(root_y),
            ctypes.byref(win_x),
            ctypes.byref(win_y),
            ctypes.byref(mask),
        )
        if not ok:
            return None
        return root_x.value, root_y.value

    def moveresize(self, xid: int, direction: int, button: int = 1) -> bool:
        if not self.lib or not self.display or not self.root or not xid:
            return False
        ptr = self.query_root_pointer()
        if ptr is None:
            return False
        rx, ry = ptr
        msg_atom = self.atom(b"_NET_WM_MOVERESIZE")
        if not msg_atom:
            return False
        self.lib.XUngrabPointer(self.display, 0)  # CurrentTime
        evt = _XEvent()
        evt.xclient.type = _X11_CLIENT_MESSAGE
        evt.xclient.send_event = 1
        evt.xclient.display = self.display
        evt.xclient.window = xid
        evt.xclient.message_type = msg_atom
        evt.xclient.format = 32
        evt.xclient.data[0] = rx
        evt.xclient.data[1] = ry
        evt.xclient.data[2] = direction
        evt.xclient.data[3] = button
        evt.xclient.data[4] = 1  # source indication: normal application
        sent = self.lib.XSendEvent(
            self.display,
            self.root,
            0,
            _X11_PROPERTY_EVENT_MASK,
            ctypes.byref(evt),
        )
        self.lib.XFlush(self.display)
        return bool(sent)

    def get_wm_state_atoms(self, xid: int) -> set[int]:
        if not self.lib or not self.display or not xid:
            return set()
        state_atom = self.atom(b"_NET_WM_STATE")
        if not state_atom:
            return set()
        actual_type = ctypes.c_ulong()
        actual_format = ctypes.c_int()
        nitems = ctypes.c_ulong()
        bytes_after = ctypes.c_ulong()
        prop = ctypes.c_void_p()
        rc = self.lib.XGetWindowProperty(
            self.display,
            xid,
            state_atom,
            0,
            1024,
            0,
            _XA_ATOM,
            ctypes.byref(actual_type),
            ctypes.byref(actual_format),
            ctypes.byref(nitems),
            ctypes.byref(bytes_after),
            ctypes.byref(prop),
        )
        result: set[int] = set()
        try:
            if rc == 0 and prop.value and actual_format.value == 32 and nitems.value > 0:
                arr = ctypes.cast(prop, ctypes.POINTER(ctypes.c_ulong))
                for i in range(nitems.value):
                    result.add(int(arr[i]))
        finally:
            if prop.value:
                self.lib.XFree(prop)
        return result

    def set_maximized(self, xid: int, action: int) -> bool:
        if not self.lib or not self.display or not self.root or not xid:
            return False
        state_atom = self.atom(b"_NET_WM_STATE")
        max_h = self.atom(b"_NET_WM_STATE_MAXIMIZED_HORZ")
        max_v = self.atom(b"_NET_WM_STATE_MAXIMIZED_VERT")
        if not (state_atom and max_h and max_v):
            return False
        evt = _XEvent()
        evt.xclient.type = _X11_CLIENT_MESSAGE
        evt.xclient.send_event = 1
        evt.xclient.display = self.display
        evt.xclient.window = xid
        evt.xclient.message_type = state_atom
        evt.xclient.format = 32
        evt.xclient.data[0] = action
        evt.xclient.data[1] = max_h
        evt.xclient.data[2] = max_v
        evt.xclient.data[3] = 1
        evt.xclient.data[4] = 0
        sent = self.lib.XSendEvent(
            self.display,
            self.root,
            0,
            _X11_PROPERTY_EVENT_MASK,
            ctypes.byref(evt),
        )
        self.lib.XFlush(self.display)
        return bool(sent)


def is_wayland_session() -> bool:
    if _SYSTEM != "Linux":
        return False
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    return session == "wayland" or (bool(os.environ.get("WAYLAND_DISPLAY")) and not os.environ.get("DISPLAY"))


class NativeFrame:
    """Provides a borderless resizable window across Windows, Linux (X11/Wayland), and macOS."""

    def __init__(
        self,
        border_width: int = 6,
        min_width: int = 1040,
        min_height: int = 640,
    ) -> None:
        self.border_width = border_width
        self.min_width = min_width
        self.min_height = min_height
        self.raw_old_ptr = None
        self.old_wndproc = None
        self.wndproc_hook = None
        self._applied = False
        self._hwnd = 0
        self._maximized_fallback = False
        self._x11 = _X11Helper()
        self._x11_active = False
        self._linux_bindings = False
        self._active_cursor = "arrow"
        self._drag_mode: str | None = None
        self._drag_start_pos: tuple[float, float] = (0.0, 0.0)
        self._drag_start_win: tuple[float, float, int, int] = (0.0, 0.0, 0, 0)

    def get_hwnd(self) -> int:
        if _SYSTEM == "Windows":
            try:
                hwnd = Window.get_window_info().window
                if hwnd:
                    return int(hwnd)
            except Exception:
                pass
            return int(user32.GetActiveWindow() or 0)
        if _SYSTEM == "Linux":
            try:
                info = Window.get_window_info()
                xid = getattr(info, "window", 0)
                if xid:
                    return int(xid)
            except Exception:
                pass
        return 0

    def detect_edge(self, x: float, y: float) -> str | None:
        """Return resize edge name when (x, y) in Kivy window coords hits the frame border."""
        if self.is_maximized():
            return None
        scale = max(1.0, float(Window.dpi or 96.0) / 96.0)
        bw = max(5.0, self.border_width * scale)
        w, h = Window.size
        left = x < bw
        right = x >= w - bw
        bottom = y < bw
        top = y >= h - bw
        if top and left:
            return "top_left"
        if top and right:
            return "top_right"
        if bottom and left:
            return "bottom_left"
        if bottom and right:
            return "bottom_right"
        if top:
            return "top"
        if bottom:
            return "bottom"
        if left:
            return "left"
        if right:
            return "right"
        return None

    def is_maximized(self) -> bool:
        if _SYSTEM == "Windows":
            hwnd = self._hwnd or self.get_hwnd()
            return bool(hwnd and user32.IsZoomed(hwnd))
        if _SYSTEM == "Linux" and self._x11_active:
            xid = self._hwnd or self.get_hwnd()
            states = self._x11.get_wm_state_atoms(xid)
            max_h = self._x11.atom(b"_NET_WM_STATE_MAXIMIZED_HORZ")
            max_v = self._x11.atom(b"_NET_WM_STATE_MAXIMIZED_VERT")
            if max_h and max_v:
                return (max_h in states) and (max_v in states)
        return self._maximized_fallback

    def is_minimized(self) -> bool:
        if _SYSTEM == "Windows":
            hwnd = self._hwnd or self.get_hwnd()
            return bool(hwnd and user32.IsIconic(hwnd))
        if _SYSTEM == "Linux" and self._x11_active:
            xid = self._hwnd or self.get_hwnd()
            hidden = self._x11.atom(b"_NET_WM_STATE_HIDDEN")
            if hidden:
                return hidden in self._x11.get_wm_state_atoms(xid)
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
            if _SYSTEM == "Linux" and self._x11_active:
                xid = self._hwnd or self.get_hwnd()
                if not self._x11.set_maximized(xid, _NET_WM_STATE_ADD):
                    Window.maximize()
                self._maximized_fallback = True
            else:
                Window.maximize()
                self._maximized_fallback = True

    def drag_window(self, touch=None) -> None:
        if _SYSTEM == "Windows":
            hwnd = self._hwnd or self.get_hwnd()
            if hwnd:
                user32.ReleaseCapture()
                user32.SendMessageW(hwnd, 0x00A1, 2, 0)
            return
        if _SYSTEM == "Linux" and self._x11_active:
            xid = self._hwnd or self.get_hwnd()
            if self._x11.moveresize(xid, _NET_WM_MOVERESIZE_MOVE):
                return
        # Fallback drag for macOS or non-EWMH environments (not supported natively on Wayland
        # unless Window.set_custom_titlebar handles it).
        if touch is not None and not is_wayland_session():
            self._drag_mode = "move"
            self._drag_start_pos = (touch.x, touch.y)
            self._drag_start_win = (Window.left, Window.top, Window.width, Window.height)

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
        if _SYSTEM == "Linux" and self._x11_active:
            xid = self._hwnd or self.get_hwnd()
            target_max = not self.is_maximized()
            action = _NET_WM_STATE_ADD if target_max else _NET_WM_STATE_REMOVE
            if self._x11.set_maximized(xid, action):
                self._maximized_fallback = target_max
                return target_max
        if self._maximized_fallback:
            Window.restore()
            self._maximized_fallback = False
            return False
        Window.maximize()
        self._maximized_fallback = True
        return True

    def apply(self, is_dark: bool = True, header_widget=None, *_args) -> None:
        if self._applied:
            return
        if _SYSTEM == "Windows":
            self._apply_windows(is_dark=is_dark)
        elif _SYSTEM == "Linux":
            self._apply_linux(header_widget=header_widget)
        elif _SYSTEM == "Darwin":
            self._apply_posix_fallback()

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

    def _apply_linux(self, header_widget=None) -> None:
        self._applied = True
        Window.borderless = True
        self._hwnd = self.get_hwnd()
        if not is_wayland_session() and self._x11.open() and self._hwnd:
            self._x11_active = True
        elif header_widget is not None and getattr(Window, "custom_titlebar", False):
            try:
                Window.set_custom_titlebar(header_widget)
            except Exception:
                pass
        self._bind_posix_resize()

    def _apply_posix_fallback(self) -> None:
        self._applied = True
        Window.borderless = True
        self._bind_posix_resize()

    def _bind_posix_resize(self) -> None:
        if self._linux_bindings:
            return
        self._linux_bindings = True
        Window.bind(
            mouse_pos=self._on_posix_mouse_pos,
            on_touch_down=self._on_posix_touch_down,
            on_touch_move=self._on_posix_touch_move,
            on_touch_up=self._on_posix_touch_up,
        )

    def _set_cursor(self, name: str) -> None:
        if name != self._active_cursor:
            self._active_cursor = name
            try:
                Window.set_system_cursor(name)
            except Exception:
                pass

    def _on_posix_mouse_pos(self, _window, pos) -> None:
        if self._drag_mode is not None:
            return
        edge = self.detect_edge(*pos)
        self._set_cursor(_EDGE_INFO[edge][1] if edge else "arrow")

    def _on_posix_touch_down(self, _window, touch) -> bool:
        if getattr(touch, "button", "left") != "left":
            return False
        edge = self.detect_edge(*touch.pos)
        if not edge:
            return False
        if _SYSTEM == "Linux" and self._x11_active:
            xid = self._hwnd or self.get_hwnd()
            direction = _EDGE_INFO[edge][0]
            if self._x11.moveresize(xid, direction):
                return True
        if is_wayland_session():
            return False
        self._drag_mode = edge
        self._drag_start_pos = (touch.x, touch.y)
        self._drag_start_win = (Window.left, Window.top, Window.width, Window.height)
        return True

    def _on_posix_touch_move(self, _window, touch) -> bool:
        if self._drag_mode is None or is_wayland_session():
            return False
        sx, sy = self._drag_start_pos
        wl, wt, ww, wh = self._drag_start_win
        dx = touch.x - sx
        dy = touch.y - sy
        if self._drag_mode == "move":
            Window.left = int(wl + dx)
            Window.top = int(wt - dy)
            return True

        scale = max(1.0, float(Window.dpi or 96.0) / 96.0)
        min_w = int(round(self.min_width * scale))
        min_h = int(round(self.min_height * scale))
        new_w, new_h = ww, wh
        new_l, new_t = wl, wt

        if "right" in self._drag_mode:
            new_w = max(min_w, int(ww + dx))
        elif "left" in self._drag_mode:
            candidate = max(min_w, int(ww - dx))
            new_l = int(wl + (ww - candidate))
            new_w = candidate

        if "bottom" in self._drag_mode:
            new_h = max(min_h, int(wh - dy))
        elif "top" in self._drag_mode:
            candidate = max(min_h, int(wh + dy))
            new_t = int(wt + (wh - candidate))
            new_h = candidate

        Window.size = (new_w, new_h)
        Window.left = new_l
        Window.top = new_t
        return True

    def _on_posix_touch_up(self, _window, _touch) -> bool:
        if self._drag_mode is not None:
            self._drag_mode = None
            return True
        return False

    def restore(self) -> None:
        if self._linux_bindings:
            Window.unbind(
                mouse_pos=self._on_posix_mouse_pos,
                on_touch_down=self._on_posix_touch_down,
                on_touch_move=self._on_posix_touch_move,
                on_touch_up=self._on_posix_touch_up,
            )
            self._linux_bindings = False
            self._set_cursor("arrow")
        if self._x11_active:
            self._x11.close()
            self._x11_active = False
        if _SYSTEM == "Windows" and self._applied and self._hwnd and self.raw_old_ptr is not None:
            try:
                SetWindowLongPtr(self._hwnd, -4, self.raw_old_ptr)
            except Exception:
                pass
        self._applied = False
