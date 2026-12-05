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


def test_compact_guide_does_not_overlap_home_controls(qt_app, tmp_path):
    from kanshan_pet.ui.windows_hotkey import HOTKEY_TEXT
    from PySide6.QtCore import QRect
    from tests.test_pet_window import StatefulController

    pet = PetWindow(StatefulController(), preference_store=PreferenceStore(tmp_path / "prefs.json"))
    pet.show()
    try:
        pet.open_first_time_guide()
        main = pet._main_window
        guide = pet._first_time_guide
        main.set_hotkey_status(HOTKEY_TEXT)
        for width, height in ((780, 457), (550, 400), (480, 360)):
            main.resize(width, height)
            qt_app.processEvents()
            controls = (main.capture_button, main.answer_button, main._hotkey_keys, guide)
            rects = [QRect(widget.mapTo(main, QPoint()), widget.size()) for widget in controls]
            assert all(main.rect().contains(rect) for rect in rects)
            assert all(
                not first.intersects(second)
                for i, first in enumerate(rects)
                for second in rects[i + 1 :]
            )
    finally:
        pet.close()


def test_guide_allows_real_history_feeding_and_settings_controls(qt_app, tmp_path):
    from kanshan_pet.application.app_controller import AppController
    from kanshan_pet.domain.history import QuestionTurn
    from kanshan_pet.infrastructure.first_time_store import FirstTimeStore
    from kanshan_pet.infrastructure.history.sqlite_history_repository import (
        SqliteHistoryRepository,
    )
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtGui import QImage
    from PySide6.QtTest import QSignalSpy
    from tests.test_app_controller_lifecycle import FakeKnowledgeClient

    data = tmp_path / "history"
    repository = SqliteHistoryRepository(data)
    try:
        image = QImage(120, 70, QImage.Format.Format_RGB32)
        image.fill(0xFF123456)
        screenshot_id = repository.save_screenshot(image)
        repository.save_turn(screenshot_id, QuestionTurn("合成问题", "合成回答"))
    finally:
        repository.close()

    controller = AppController(history_data_dir=data, knowledge_client=FakeKnowledgeClient())
    pet = PetWindow(controller, preference_store=PreferenceStore(tmp_path / "preferences.json"))
    store = FirstTimeStore(tmp_path / "first_time.ini")
    stopped = QSignalSpy(controller.shutdown_complete)
    pet.show()
    try:
        pet.offer_first_time_guide(store)
        main = pet._main_window
        guide = pet._first_time_guide

        def click(button):
            qt_app.processEvents()
            point = button.mapTo(main, button.rect().center())
            assert main.childAt(point) is button
            QTest.mouseClick(main.windowHandle(), Qt.MouseButton.LeftButton, pos=point)
            qt_app.processEvents()

        click(guide.next_button)
        thumbnails = QSignalSpy(controller.history_controller.thumbnail_ready)
        click(main._nav.button(1))
        assert main._pages.currentIndex() == 1 and guide.step == 1
        if thumbnails.count() == 0:
            loop = QEventLoop()
            controller.history_controller.thumbnail_ready.connect(loop.quit)
            QTimer.singleShot(3000, loop.quit)
            loop.exec()
        assert thumbnails.count() > 0
        thumb = main.history._thumbnails[screenshot_id]
        point = thumb.mapTo(main, thumb.rect().center())
        assert main.childAt(point) is thumb
        QTest.mousePress(main.windowHandle(), Qt.MouseButton.LeftButton, pos=point)
        assert thumb._origin is not None
        QTest.mouseRelease(main.windowHandle(), Qt.MouseButton.LeftButton, pos=point)
        # Existing native drag dispatch is tested separately; exercise the
        # guide's continuity across drag and note processing signals here.
        thumb.drag_started.emit()
        assert pet._thumbnail_drag and guide.isVisible()
        assert controller.feeding_controller.begin(screenshot_id)
        thumb.drag_finished.emit(True)
        assert controller.feeding_controller.busy and guide.step == 1
        click(main._nav.button(4))
        assert main._pages.currentIndex() == 4 and guide.step == 1
        click(guide.next_button)
        assert guide.step == 2 and controller.feeding_controller.busy
        click(main._nav.button(2))
        assert main._pages.currentIndex() == 2
        click(main.outfit_picker.buttons["pixel"])
        assert pet.active_outfit_id == "pixel" and guide.step == 2
        click(main._nav.button(3))
        checked = pet._idle_actions_enabled
        click(main.idle_picker.actions_button)
        assert pet._idle_actions_enabled != checked and guide.step == 2
        assert not store.is_completed()
        click(guide.next_button)
        assert store.is_completed() and not guide.isVisible()
        assert controller.feeding_controller.busy
    finally:
        loop = QEventLoop()
        controller.shutdown_complete.connect(loop.quit)
        pet.close()
        if stopped.count() == 0:
            QTimer.singleShot(3000, loop.quit)
            loop.exec()
        assert stopped.count() == 1
