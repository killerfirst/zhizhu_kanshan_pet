from kanshan_pet.application.history_controller import HistoryController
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
