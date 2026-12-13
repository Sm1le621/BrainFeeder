"""Windows-only window effects: rounded corners and blur-behind for the frameless window.

Uses only ctypes from the standard library. On other platforms every call is a no-op.
"""

from __future__ import annotations

import ctypes
import sys

_DWMWA_WINDOW_CORNER_PREFERENCE = 33
_DWMWCP_DONOTROUND = 1
_DWMWCP_ROUND = 2

_WCA_ACCENT_POLICY = 19
_ACCENT_DISABLED = 0
_ACCENT_ENABLE_BLURBEHIND = 3


class _AccentPolicy(ctypes.Structure):
    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint),
        ("AnimationId", ctypes.c_int),
    ]


class _WindowCompositionAttribData(ctypes.Structure):
    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.c_void_p),
        ("SizeOfData", ctypes.c_size_t),
    ]


def is_supported() -> bool:
    return sys.platform == "win32" and sys.getwindowsversion().build >= 17134


def set_rounded_corners(hwnd: int, rounded: bool) -> None:
    """Windows 11: square corners while the window fills the screen, rounded otherwise."""
    if not is_supported() or sys.getwindowsversion().build < 22000:
        return
    try:
        pref = ctypes.c_int(_DWMWCP_ROUND if rounded else _DWMWCP_DONOTROUND)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), _DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), ctypes.sizeof(pref)
        )
    except (AttributeError, OSError):
        pass


def apply(hwnd: int, blur: bool) -> bool:
    if not is_supported():
        return False
    try:
        hwnd_ = ctypes.c_void_p(hwnd)
        if sys.getwindowsversion().build >= 22000:  # Windows 11: native rounded corners
            pref = ctypes.c_int(_DWMWCP_ROUND)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd_, _DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(pref), ctypes.sizeof(pref)
            )
        accent = _AccentPolicy(_ACCENT_ENABLE_BLURBEHIND if blur else _ACCENT_DISABLED, 0, 0, 0)
        data = _WindowCompositionAttribData(
            _WCA_ACCENT_POLICY, ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p), ctypes.sizeof(accent)
        )
        set_attr = ctypes.windll.user32.SetWindowCompositionAttribute
        return bool(set_attr(hwnd_, ctypes.byref(data)))
    except (AttributeError, OSError):
        return False
