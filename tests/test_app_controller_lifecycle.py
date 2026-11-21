from kanshan_pet.application.app_controller import AppController
from PySide6.QtCore import QObject, Signal


class FakeCaptureService(QObject):
    def __init__(self):
        super().__init__()
        self.closed = 0

    def capture(self):
        raise AssertionError("capture is not used in lifecycle test")

    def shutdown(self):
        self.closed += 1


class FakeOCRService(QObject):
    result_ready = Signal(str, object)
    failed = Signal(str, object)
    stopped = Signal()

    def __init__(self):
        super().__init__()
        self.started = 0
        self.closed = 0

    def start(self):
        self.started += 1

    def shutdown(self):
        self.closed += 1
        self.stopped.emit()

    def cancel(self, _task_id):
        return True

    def recognize(self, *_args):
        return True


def test_app_controller_owns_and_closes_application_services_once(qt_app):
    capture = FakeCaptureService()
    ocr = FakeOCRService()
    app = AppController(capture_service=capture, ocr_service=ocr)

    app.start()
    app.start()
    app.shutdown()
    app.shutdown()

    assert ocr.started == 1
    assert capture.closed == 1
    assert ocr.closed == 1


def test_app_controller_forwards_current_no_text_feedback_signal(qt_app):
    app = AppController(capture_service=FakeCaptureService(), ocr_service=FakeOCRService())
    received = []
    app.no_text_detected.connect(received.append)

    app.question_controller.no_text_detected.emit("current-task")

    assert received == ["current-task"]
    app.shutdown()
