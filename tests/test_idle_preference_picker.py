"""The idle popup reports selections without owning preference storage."""

from kanshan_pet.ui.idle_preference_picker import IdlePreferencePicker
from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest


def test_picker_shows_current_variant_and_emits_selection(qt_app):
    picker = IdlePreferencePicker()
    try:
        picker.set_options(2, 1, False)
        assert list(picker.buttons) == [0, 1, 2]
        assert "当前" in picker.buttons[1].text()
        assert not picker.actions_button.isChecked()
        selected = QSignalSpy(picker.idle_variant_selected)
        picker.show()
        picker.buttons[2].click()
        assert selected.count() == 1
        assert selected.at(0) == [2]
        assert not picker.isVisible()
    finally:
        picker.close()


def test_picker_single_idle_and_toggle_signal(qt_app):
    picker = IdlePreferencePicker()
    try:
        picker.set_options(0, 0, True)
        assert list(picker.buttons) == [0]
        assert picker.actions_button.isChecked()
        assert "已开启" in picker.actions_button.text()
        toggled = QSignalSpy(picker.idle_actions_toggled)
        picker.show()
        QTest.mouseClick(picker.actions_button, Qt.MouseButton.LeftButton)
        assert toggled.count() == 1
        assert toggled.at(0) == [False]
        assert picker.isVisible()
        assert "已关闭" in picker.actions_button.text()
        QTest.keyClick(picker, Qt.Key.Key_Escape)
        assert not picker.isVisible()
    finally:
        picker.close()
