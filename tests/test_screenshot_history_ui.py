from datetime import UTC, datetime

from kanshan_pet.domain.history import ScreenshotHistoryItem, ScreenshotId
from kanshan_pet.ui.screenshot_history_window import ScreenshotHistoryWindow
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QPushButton


class FakeHistory(QObject):
    screenshots_listed = Signal(object)
    thumbnail_ready = Signal(object, object)
    screenshot_saved = Signal(object)
    original_loaded = Signal(object, object)
    screenshot_deleted = Signal(object, bool)
    failed = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.list_requests = 0
        self.load_requests = []
        self.delete_requests = []

    def list_screenshots(self):
        self.list_requests += 1

    def load_original(self, screenshot_id):
        self.load_requests.append(screenshot_id)

    def delete_screenshot(self, screenshot_id):
        self.delete_requests.append(screenshot_id)


def test_history_lists_records_and_opens_original(qt_app):
    history = FakeHistory()
    window = ScreenshotHistoryWindow(history, confirm_delete=lambda _item: True)
    history.screenshots_listed.emit(
        (
            ScreenshotHistoryItem(
                ScreenshotId("one"),
                datetime(2026, 1, 1, tzinfo=UTC),
                "screenshots/one.png",
                10,
                8,
            ),
        )
    )
    window.show()
    qt_app.processEvents()
    assert window.record_list.count() == 1
    next(button for button in window.findChildren(QPushButton) if button.text() == "查看").click()
    assert history.load_requests == [ScreenshotId("one")]
    image = QImage(10, 8, QImage.Format.Format_ARGB32)
    image.fill(QColor("#112233"))
    history.original_loaded.emit(ScreenshotId("one"), image)
    qt_app.processEvents()
    assert window.preview_dialog is not None
    assert window.preview_dialog.isVisible()
    next(button for button in window.findChildren(QPushButton) if button.text() == "删除").click()
    assert history.delete_requests == [ScreenshotId("one")]
    history.screenshot_deleted.emit(ScreenshotId("one"), True)
    assert window.preview_dialog is None
    window.close()


def test_history_deletes_only_confirmed_single_record(qt_app):
    history = FakeHistory()
    window = ScreenshotHistoryWindow(history, confirm_delete=lambda _item: True)
    item = ScreenshotHistoryItem(
        ScreenshotId("one"),
        datetime(2026, 1, 1, tzinfo=UTC),
        "screenshots/one.png",
        10,
        8,
    )
    history.screenshots_listed.emit((item,))
    next(button for button in window.findChildren(QPushButton) if button.text() == "删除").click()
    assert history.delete_requests == [ScreenshotId("one")]
    window.close()


def test_cancelled_delete_does_not_call_repository(qt_app):
    history = FakeHistory()
    window = ScreenshotHistoryWindow(history, confirm_delete=lambda _item: False)
    history.screenshots_listed.emit(
        (
            ScreenshotHistoryItem(
                ScreenshotId("one"), datetime.now(UTC), "screenshots/one.png", 1, 1
            ),
        )
    )
    next(button for button in window.findChildren(QPushButton) if button.text() == "删除").click()
    assert history.delete_requests == []
    window.close()


def test_unreadable_original_is_reported_to_user(qt_app):
    history = FakeHistory()
    window = ScreenshotHistoryWindow(history)
    try:
        window.show()
        key = ScreenshotId("broken")
        history.screenshots_listed.emit(
            (ScreenshotHistoryItem(key, datetime.now(UTC), "screenshots/broken.png", 10, 8),)
        )
        history.thumbnail_ready.emit(key, None)
        assert window._thumbnails[key].text() == "原图无法读取"
        next(
            button for button in window.findChildren(QPushButton) if button.text() == "查看"
        ).click()
        history.original_loaded.emit(key, None)
        assert "原图无法读取" in window.status.text()
        assert window.preview_dialog is None
    finally:
        window.close()


def test_refresh_requests_current_repository_state(qt_app):
    history = FakeHistory()
    window = ScreenshotHistoryWindow(history)
    initial_requests = history.list_requests
    window.refresh()
    assert history.list_requests == initial_requests + 1
    window.close()


def test_late_original_response_after_close_does_not_reopen_preview(qt_app):
    history = FakeHistory()
    window = ScreenshotHistoryWindow(history)
    window.show()
    requested = ScreenshotId("late")
    window._open(requested)
    window.close()
    image = QImage(2, 2, QImage.Format.Format_ARGB32)
    image.fill(QColor("#abcdef"))
    history.original_loaded.emit(requested, image)
    qt_app.processEvents()
    assert window.preview_dialog is None
