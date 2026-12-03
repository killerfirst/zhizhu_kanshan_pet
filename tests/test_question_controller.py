from kanshan_pet.application.ports import CaptureCancelled, CaptureCompleted, ImageFrame
from kanshan_pet.application.question_controller import QuestionController
from kanshan_pet.domain.question import OCRResult
from kanshan_pet.domain.task import TaskState
from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QImage


class FakeCaptureHandle(QObject):
    completed = Signal(object)

    def cancel(self):
        self.completed.emit(CaptureCancelled())
        return True


class FakeCaptureService:
    def __init__(self):
        self.handles = []

    def capture(self):
        handle = FakeCaptureHandle()
        self.handles.append(handle)
        return handle


class FakeOCRService(QObject):
    result_ready = Signal(str, object)
    failed = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.requests = []
        self.cancelled = []

    def recognize(self, task_id, image):
        self.requests.append((task_id, image))

    def cancel(self, task_id):
        self.cancelled.append(task_id)
        return True


def _controller():
    capture = FakeCaptureService()
    ocr = FakeOCRService()
    return QuestionController(capture, ocr), capture, ocr


def test_cancelled_capture_never_starts_ocr(qt_app):
    controller, capture, ocr = _controller()
    task_id = controller.begin_capture()

    assert controller.cancel(task_id) is True

    assert controller.state is TaskState.CANCELLED
    assert ocr.requests == []


def test_current_ocr_result_becomes_editable_review_draft(qt_app):
    controller, capture, ocr = _controller()
    task_id = controller.begin_capture()
    image = ImageFrame(QImage(4, 4, QImage.Format.Format_RGB32), QRect(0, 0, 4, 4))
    capture.handles[0].completed.emit(CaptureCompleted(image))
    reviewed = []
    controller.review_ready.connect(
        lambda received_id, draft: reviewed.append((received_id, draft))
    )
    ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="页面中的问题"))

    assert controller.state is TaskState.REVIEW_REQUIRED
    assert reviewed[0][0] == str(task_id)
    assert reviewed[0][1].text == "页面中的问题"
    assert reviewed[0][1].quality_warning == "score_unavailable"


def test_current_empty_ocr_result_emits_distinct_no_text_feedback(qt_app):
    controller, capture, ocr = _controller()
    task_id = controller.begin_capture()
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    capture.handles[0].completed.emit(CaptureCompleted(ImageFrame(image, QRect(0, 0, 4, 4))))
    feedback = []
    reviewed = []
    controller.no_text_detected.connect(feedback.append)
    controller.review_ready.connect(
        lambda received_id, draft: reviewed.append((received_id, draft))
    )

    ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text=" \n "))

    assert feedback == [str(task_id)]
    assert reviewed[0][0] == str(task_id)
    assert reviewed[0][1].text == ""
    assert controller.state is TaskState.REVIEW_REQUIRED


def test_worker_failure_is_not_reported_as_no_text(qt_app):
    controller, capture, ocr = _controller()
    task_id = controller.begin_capture()
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    capture.handles[0].completed.emit(CaptureCompleted(ImageFrame(image, QRect(0, 0, 4, 4))))
    no_text = []
    failures = []
    controller.no_text_detected.connect(no_text.append)
    controller.failed.connect(lambda received_id, error: failures.append((received_id, error)))

    ocr.failed.emit(str(task_id), RuntimeError("synthetic worker failure"))

    assert no_text == []
    assert len(failures) == 1
    assert failures[0][0] == str(task_id)
    assert controller.state is TaskState.FAILED


def test_stale_ocr_result_cannot_replace_current_task(qt_app):
    controller, capture, ocr = _controller()
    old_task = controller.begin_capture()
    old_image = QImage(4, 4, QImage.Format.Format_RGB32)
    capture.handles[0].completed.emit(CaptureCompleted(ImageFrame(old_image, QRect(0, 0, 4, 4))))
    current_task = controller.begin_capture()
    new_image = QImage(4, 4, QImage.Format.Format_RGB32)
    capture.handles[1].completed.emit(CaptureCompleted(ImageFrame(new_image, QRect(0, 0, 4, 4))))
    reviewed = []
    controller.review_ready.connect(lambda received_id, draft: reviewed.append(received_id))
    no_text_feedback = []
    controller.no_text_detected.connect(no_text_feedback.append)

    ocr.result_ready.emit(str(old_task), OCRResult(task_id=old_task, text=""))
    ocr.result_ready.emit(str(current_task), OCRResult(task_id=current_task, text="新结果"))

    assert reviewed == [str(current_task)]
    assert no_text_feedback == []
    assert controller.task_id == current_task
    assert controller.state is TaskState.REVIEW_REQUIRED


def test_duplicate_capture_completion_does_not_duplicate_ocr_or_persistence(qt_app):
    controller, capture, ocr = _controller()
    controller.begin_capture()
    archived = []
    controller.capture_completed.connect(lambda *args: archived.append(args))
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    outcome = CaptureCompleted(ImageFrame(image, image.rect()))
    capture.handles[0].completed.emit(outcome)
    capture.handles[0].completed.emit(outcome)
    assert len(ocr.requests) == len(archived) == 1


def test_ocr_submission_refusal_without_signal_leaves_waiting_state(qt_app):
    controller, capture, ocr = _controller()
    ocr.recognize = lambda *_args: False
    task = controller.begin_capture()
    failures = []
    controller.failed.connect(lambda *args: failures.append(args))
    image = QImage(4, 4, QImage.Format.Format_RGB32)
    capture.handles[0].completed.emit(CaptureCompleted(ImageFrame(image, image.rect())))
    assert controller.state is TaskState.FAILED
    assert len(failures) == 1 and failures[0][0] == str(task)
