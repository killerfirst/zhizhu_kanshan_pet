from kanshan_pet.application.history_controller import HistoryController
from kanshan_pet.domain.history import ScreenshotId
from kanshan_pet.infrastructure.history.sqlite_history_repository import (
    SqliteHistoryRepository,
)
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QColor, QImage


def wait_for(signal, trigger, timeout=3000):
    loop = QEventLoop()
    result = []
    signal.connect(lambda value: (result.append(value), loop.quit()))
    trigger()
    QTimer.singleShot(timeout, loop.quit)
    loop.exec()
    assert result, "timed out waiting for history operation"
    return result[0]


def test_history_io_runs_asynchronously_and_worker_shuts_down(qt_app, tmp_path) -> None:
    controller = HistoryController(tmp_path, SqliteHistoryRepository)
    image = QImage(3, 2, QImage.Format.Format_ARGB32)
    image.fill(QColor("#abcdef"))
    saved = wait_for(controller.screenshot_saved, lambda: controller.save_screenshot(image))
    listed = wait_for(controller.screenshots_listed, controller.list_screenshots)
    assert listed[0].id == saved
    stopped = []
    loop = QEventLoop()
    controller.shutdown_complete.connect(lambda: (stopped.append(True), loop.quit()))
    controller.shutdown()
    QTimer.singleShot(3000, loop.quit)
    loop.exec()
    assert stopped


def test_thumbnails_are_derived_and_deleted_with_original(qt_app, tmp_path):
    controller = HistoryController(tmp_path, SqliteHistoryRepository)
    ready = []
    controller.thumbnail_ready.connect(lambda key, image: ready.append((key, image)))
    image = QImage(480, 240, QImage.Format.Format_RGB32)
    image.fill(QColor("#345678"))
    try:
        saved = wait_for(controller.screenshot_saved, lambda: controller.save_screenshot(image))
        loop = QEventLoop()
        controller.thumbnail_ready.connect(loop.quit)
        controller.list_screenshots()
        QTimer.singleShot(3000, loop.quit)
        loop.exec()
        assert len(ready) == 1
        key, preview = ready[0]
        assert key == saved
        assert (preview.width(), preview.height()) == (160, 80)
        assert preview.pixelColor(30, 30) == QColor("#345678")
        assert len(tuple(tmp_path.rglob("*.png"))) == 1
        controller.delete_screenshot(ScreenshotId(saved.value))
        assert wait_for(controller.screenshots_listed, controller.list_screenshots) == ()
        assert not tuple(tmp_path.rglob("*.png"))
    finally:
        loop = QEventLoop()
        controller.shutdown_complete.connect(loop.quit)
        controller.shutdown()
        QTimer.singleShot(3000, loop.quit)
        loop.exec()


def test_history_close_failure_still_finishes_thread_and_releases_worker(qt_app, tmp_path):
    class CloseFailure(SqliteHistoryRepository):
        def close(self):
            super().close()
            raise OSError("synthetic close error")

    controller = HistoryController(tmp_path, CloseFailure)
    errors = []
    controller.failed.connect(lambda *args: errors.append(args))
    observed = []
    loop = QEventLoop()
    controller.shutdown_complete.connect(lambda: (observed.append(True), loop.quit()))
    controller.shutdown()
    QTimer.singleShot(5000, loop.quit)
    loop.exec()
    assert observed == [True]
    assert errors == [("close", "synthetic close error")]
    assert not controller._thread.isRunning()
