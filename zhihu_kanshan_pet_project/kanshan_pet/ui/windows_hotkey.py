"""One GUI-thread Windows hotkey, active for the desktop session."""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Callable
from ctypes.wintypes import BOOL, HWND, MSG, UINT

from PySide6.QtCore import QAbstractNativeEventFilter
from PySide6.QtWidgets import QApplication

HOTKEY_TEXT = "Alt + Shift + G"
_HOTKEY_ID = 0x4B53
_WM_HOTKEY = 0x0312
_MODIFIERS = 0x4000 | 0x0001 | 0x0004  # No repeat, Alt, Shift
_ERROR_HOTKEY_ALREADY_REGISTERED = 1409


class WindowsCaptureHotkey(QAbstractNativeEventFilter):
    def __init__(self, capture: Callable[[], None]) -> None:
        super().__init__()
        self._capture = capture
        self._registered = False
        self.status = "全局快捷键仅在 Windows 桌面可用"
        self._app = QApplication.instance()
        if sys.platform != "win32" or self._app.platformName() != "windows":
            return
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.RegisterHotKey.argtypes = (HWND, UINT, UINT, UINT)
        self._user32.RegisterHotKey.restype = BOOL
        self._user32.UnregisterHotKey.argtypes = (HWND, UINT)
        self._user32.UnregisterHotKey.restype = BOOL
        if self._user32.RegisterHotKey(None, _HOTKEY_ID, _MODIFIERS, ord("G")):
            self._registered = True
            self._app.installNativeEventFilter(self)
            self.status = HOTKEY_TEXT
        elif ctypes.get_last_error() == _ERROR_HOTKEY_ALREADY_REGISTERED:
            self.status = f"{HOTKEY_TEXT} 已被占用，可用按钮或右键截图"
        else:
            self.status = "全局快捷键注册失败，可用按钮或右键截图"

    def nativeEventFilter(self, event_type, message) -> tuple[bool, int]:
        if self._registered and event_type in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            event = MSG.from_address(int(message))
            if event.message == _WM_HOTKEY and event.wParam == _HOTKEY_ID:
                self._capture()
                return True, 0
        return False, 0

    def close(self) -> None:
        if self._registered:
            self._registered = False
            self._app.removeNativeEventFilter(self)
            self._user32.UnregisterHotKey(None, _HOTKEY_ID)
