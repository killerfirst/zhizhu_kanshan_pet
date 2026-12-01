from kanshan_pet.ui.pet_action_menu import PetActionMenu
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget


def test_menu_has_current_actions_and_disabled_future_placeholders(qt_app):
    menu = PetActionMenu()
    labels = {button.text(): button for button in menu.buttons}
    assert {"截图识别", "截图历史", "设置", "桌宠装扮", "退出"}.issubset(labels)
    assert not labels["设置"].isEnabled()
    assert not labels["桌宠装扮"].isEnabled()
    menu.close()


def test_idle_settings_entry_is_available_without_enabling_full_settings(qt_app):
    menu = PetActionMenu()
    try:
        labels = {button.text(): button for button in menu.buttons}
        assert "待机设置" in labels
        assert not labels["设置"].isEnabled()
        received = []
        menu.action_triggered.connect(received.append)
        labels["待机设置"].click()
        assert received == ["待机设置"]
    finally:
        menu.close()


def test_menu_positions_inside_available_screen_and_escape_closes(qt_app):
    menu = PetActionMenu()
    screen = qt_app.primaryScreen()
    area = screen.availableGeometry()
    menu.popup_at(area.bottomRight())
    qt_app.processEvents()
    assert area.contains(menu.geometry())
    assert menu.isVisible()
    QTest.keyClick(menu, Qt.Key.Key_Escape)
    qt_app.processEvents()
    assert not menu.isVisible()


def test_menu_action_emits_action_name(qt_app):
    menu = PetActionMenu()
    received = []
    menu.action_triggered.connect(received.append)
    button = next(button for button in menu.buttons if button.text() == "截图历史")
    button.click()
    assert received == ["截图历史"]


def test_current_answer_action_starts_disabled_and_emits_when_enabled(qt_app):
    menu = PetActionMenu()
    try:
        button = next(button for button in menu.buttons if button.text() == "查看当前回答")
        assert not button.isEnabled()
        received = []
        menu.action_triggered.connect(received.append)
        menu.set_action_enabled("查看当前回答", True)
        button.click()
        assert received == ["查看当前回答"]
    finally:
        menu.close()


def test_clicking_another_window_dismisses_popup(qt_app):
    menu = PetActionMenu()
    other = QWidget()
    other.setGeometry(20, 20, 100, 100)
    other.show()
    menu.popup_at(qt_app.primaryScreen().availableGeometry().bottomRight())
    qt_app.processEvents()
    QTest.mouseClick(other, Qt.MouseButton.LeftButton)
    qt_app.processEvents()
    assert not menu.isVisible()
    other.close()
