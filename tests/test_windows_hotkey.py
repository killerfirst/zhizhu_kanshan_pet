from ctypes import addressof
from ctypes.wintypes import MSG

import pytest
from kanshan_pet.ui.windows_hotkey import _HOTKEY_ID, _WM_HOTKEY, WindowsCaptureHotkey
from PySide6.QtCore import QByteArray


@pytest.mark.parametrize("delivery", [b"windows_generic_MSG", b"windows_dispatcher_MSG"])
def test_only_registered_capture_message_triggers_capture(qt_app, delivery):
    calls = []
    hotkey = WindowsCaptureHotkey(lambda: calls.append(True))
    message = MSG()
    message.message = _WM_HOTKEY
    message.wParam = _HOTKEY_ID
    assert hotkey.nativeEventFilter(QByteArray(delivery), addressof(message)) == (False, 0)
    hotkey._registered = True
    try:
        message.wParam += 1
        assert hotkey.nativeEventFilter(QByteArray(delivery), addressof(message)) == (False, 0)
        message.wParam = _HOTKEY_ID
        assert hotkey.nativeEventFilter(QByteArray(delivery), addressof(message)) == (True, 0)
        assert calls == [True]
    finally:
        hotkey._registered = False
