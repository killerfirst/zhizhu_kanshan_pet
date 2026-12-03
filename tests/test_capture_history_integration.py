from kanshan_pet.application.app_controller import AppController
from kanshan_pet.application.ports import (
    CaptureCancelled,
    CaptureCompleted,
    CaptureFailure,
    ImageFrame,
)
from kanshan_pet.capture.capture_service import CaptureHandle
from kanshan_pet.domain.history import ScreenshotId
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QImage


class ControlledCapture(QObject):
    def __init__(self, outcome):
        super().__init__()
        self.outcome = outcome

    def capture(self):
        handle = CaptureHandle(self)
        QTimer.singleShot(0, lambda: handle._complete(self.outcome))
        return handle

    def shutdown(self):
        pass


class NoopKnowledge(QObject):
    answer_ready = Signal(str, object)
    failed = Signal(str, object)
    closed = Signal()

    def start(self):
        pass

    def close(self):
        self.closed.emit()


class ControlledOCR(QObject):
    result_ready = Signal(str, object)
    failed = Signal(str, object)
    stopped = Signal()

    def start(self):
        pass

    def recognize(self, task_id, _image):
        self.failed.emit(task_id, RuntimeError("synthetic OCR failure"))

    def cancel(self, _task_id):
        return True

    def shutdown(self):
        self.stopped.emit()


def wait_for(signal, trigger, timeout=3000):
    from PySide6.QtCore import QEventLoop

    loop = QEventLoop()
    values = []
    signal.connect(lambda *args: (values.append(args), loop.quit()))
    trigger()
    QTimer.singleShot(timeout, loop.quit)
    loop.exec()
    assert values, "timed out waiting for application history event"
    return values[0]


def test_successful_capture_is_archived_even_if_ocr_fails(qt_app, tmp_path):
    image = QImage(4, 3, QImage.Format.Format_ARGB32)
    image.fill(0xFF123456)
    app = AppController(
        capture_service=ControlledCapture(CaptureCompleted(ImageFrame(image, image.rect()))),
        ocr_service=ControlledOCR(),
        knowledge_client=NoopKnowledge(),
        history_data_dir=tmp_path,
    )
    (saved_id,) = wait_for(app.history_controller.screenshot_saved, app.begin_capture)
    (listed,) = wait_for(
        app.history_controller.screenshots_listed, app.history_controller.list_screenshots
    )
    assert isinstance(saved_id, ScreenshotId)
    assert len(listed) == 1
    assert listed[0].id == saved_id
    assert (tmp_path / listed[0].relative_path).is_file()
    wait_for(app.shutdown_complete, app.shutdown)


def test_cancelled_capture_is_not_archived(qt_app, tmp_path):
    app = AppController(
        capture_service=ControlledCapture(CaptureCancelled()),
        ocr_service=ControlledOCR(),
        knowledge_client=NoopKnowledge(),
        history_data_dir=tmp_path,
    )
    app.begin_capture()
    (listed,) = wait_for(
        app.history_controller.screenshots_listed, app.history_controller.list_screenshots
    )
    assert listed == ()
    wait_for(app.shutdown_complete, app.shutdown)


def test_capture_failure_is_not_archived(qt_app, tmp_path):
    app = AppController(
        capture_service=ControlledCapture(CaptureFailure("synthetic capture failure")),
        ocr_service=ControlledOCR(),
        knowledge_client=NoopKnowledge(),
        history_data_dir=tmp_path,
    )
    app.begin_capture()
    (listed,) = wait_for(
        app.history_controller.screenshots_listed,
        app.history_controller.list_screenshots,
    )
    assert listed == ()
    wait_for(app.shutdown_complete, app.shutdown)
