from kanshan_pet.infrastructure.preferences import PreferenceStore
from kanshan_pet.ui.animation_player import AnimationPlayer
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest


def test_right_click_opens_main_window_and_closing_keeps_pet(qt_app, tmp_path):
    pet = PetWindow(preference_store=PreferenceStore(tmp_path / "preferences.ini"))
    try:
        pet.show()
        QTest.mouseClick(pet, Qt.MouseButton.RightButton, pos=QPoint(64, 64))
        assert pet._menu.isVisible()
        button = next(button for button in pet._menu.buttons if button.text() == "打开主窗口")
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        assert not pet._menu.isVisible()
        assert pet._main_window.isVisible()
        pet._main_window.close()
        assert pet.isVisible()
        pet.open_main_window()
        pet._main_window.exit_button.click()
        assert not pet.isVisible()
        assert not pet._main_window.isVisible()
    finally:
        pet.close()


def test_double_click_still_plays_click_interaction(qt_app, tmp_path):
    pet = PetWindow(preference_store=PreferenceStore(tmp_path / "preferences.ini"))
    try:
        pet.show()
        center = QPoint(64, 64)
        player = pet.findChild(AnimationPlayer)
        QTest.mouseDClick(pet, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseRelease(pet, Qt.MouseButton.LeftButton, pos=center)
        assert pet._main_window is None
        assert player.active_name == "clicked"
    finally:
        pet.close()
