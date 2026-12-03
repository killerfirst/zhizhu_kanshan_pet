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


class SearchableHistory(FakeHistory):
    screenshots_searched = Signal(str, object)
    completed = Signal(str, str, object)
    operation_failed = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.search_requests = []
        self.bulk_requests = []

    def search_screenshots(self, query, request_id):
        self.search_requests.append((query, request_id))

    def delete_all_screenshots(self, request_id):
        self.bulk_requests.append(request_id)


def test_delete_all_requires_confirmation_and_ignores_current_search(qt_app):
    history = SearchableHistory()
    confirmed = [False, True]
    window = ScreenshotHistoryWindow(history, confirm_delete_all=lambda: confirmed.pop(0))
    try:
        window.show()
        window.search.setText("没有匹配")
        window.refresh()
        query_id = history.search_requests[-1][1]
        history.screenshots_searched.emit(query_id, ())
        window.delete_all_button.click()
        assert not history.bulk_requests
        window.delete_all_button.click()
        assert len(history.bulk_requests) == 1
        request_id = history.bulk_requests[0]
        assert not window.delete_all_button.isEnabled()
        assert not window.record_list.isEnabled()
        history.screenshots_searched.emit(query_id, ())
        assert "删除" in window.status.text()
        history.completed.emit("delete_all_screenshots", "old", 10)
        assert not window.delete_all_button.isEnabled()
        history.completed.emit("delete_all_screenshots", request_id, 105)
        assert window.delete_all_button.isEnabled()
        assert history.search_requests[-1][0] == "没有匹配"
        history.screenshots_searched.emit(history.search_requests[-1][1], ())
        assert "105" in window.status.text()
    finally:
        window.close()


def test_delete_all_failure_refreshes_and_allows_retry(qt_app):
    history = SearchableHistory()
    window = ScreenshotHistoryWindow(history, confirm_delete_all=lambda: True)
    try:
        window.show()
        item = ScreenshotHistoryItem(
            ScreenshotId("one"), datetime.now(UTC), "screenshots/one.png", 1, 1
        )
        history.screenshots_searched.emit(history.search_requests[-1][1], (item,))
        window.delete_all_button.click()
        history.operation_failed.emit("delete_all_screenshots", history.bulk_requests[-1])
        history.screenshots_searched.emit(history.search_requests[-1][1], (item,))
        assert window.record_list.count() == 1
        assert "失败" in window.status.text()
        assert window.delete_all_button.isEnabled()
    finally:
        window.close()


def test_real_history_bulk_delete_updates_window_and_does_not_delete_notes(qt_app, tmp_path):
    from kanshan_pet.application.history_controller import HistoryController
    from kanshan_pet.domain.history import QuestionTurn
    from kanshan_pet.infrastructure.history.sqlite_history_repository import (
        SqliteHistoryRepository,
    )
    from PySide6.QtCore import QEventLoop, QTimer

    repo = SqliteHistoryRepository(tmp_path)
    image = QImage(20, 10, QImage.Format.Format_RGB32)
    image.fill(QColor("#547660"))
    try:
        matching = repo.save_screenshot(image)
        repo.save_screenshot(image)
        repo.save_turn(matching, QuestionTurn("合成关键词", "合成答案"))
        repo.save_note("note", "合成笔记", "digest")
    finally:
        repo.close()

    def wait_until(predicate):
        loop = QEventLoop()
        timer = QTimer(interval=10)
        timer.timeout.connect(lambda: loop.quit() if predicate() else None)
        timeout = QTimer(interval=5000, singleShot=True)
        timeout.timeout.connect(loop.quit)
        if not predicate():
            timer.start()
            timeout.start()
            loop.exec()
        timer.stop()
        timeout.stop()
        assert predicate()

    history = HistoryController(tmp_path, SqliteHistoryRepository)
    stopped = []
    history.shutdown_complete.connect(lambda: stopped.append(True))
    window = ScreenshotHistoryWindow(history, confirm_delete_all=lambda: True)
    try:
        window.show()
        window.search.setText("合成关键词")
        window.refresh()
        wait_until(lambda: window.record_list.count() == 1)
        window.delete_all_button.click()
        wait_until(lambda: "已删除 2 张" in window.status.text())
        assert window.record_list.count() == 0
        assert not list(tmp_path.glob("screenshots/*.png"))
    finally:
        window.close()
        history.shutdown()
        wait_until(lambda: bool(stopped))
    repo = SqliteHistoryRepository(tmp_path)
    try:
        assert repo.list_screenshots() == ()
        assert repo.load_turns(matching) == ()
        assert repo.list_notes()[0].text == "合成笔记"
    finally:
        repo.close()


def test_default_bulk_confirmation_explains_scope_and_defaults_to_no(qt_app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    history = SearchableHistory()
    window = ScreenshotHistoryWindow(history)
    seen = []

    def confirm(_parent, title, text, buttons, default):
        seen.append((title, text, buttons, default))
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "warning", confirm)
    try:
        window.delete_all_button.click()
        assert len(seen) == 1
        assert "搜索结果之外" in seen[0][1]
        assert "知识笔记会保留" in seen[0][1]
        assert seen[0][3] == QMessageBox.StandardButton.No
        assert not history.bulk_requests
    finally:
        window.close()
