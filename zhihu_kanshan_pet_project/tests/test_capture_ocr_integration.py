import sys
from pathlib import Path

from kanshan_pet.application.ports import CaptureCompleted, ImageFrame
from kanshan_pet.application.question_controller import QuestionController
from kanshan_pet.capture.capture_service import CaptureHandle
from kanshan_pet.ocr.service import OCRService
from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QImage
from PySide6.QtTest import QSignalSpy


class ImmediateCapture(QObject):
    def __init__(self, frame):
        super().__init__()
        self.frame = frame
        self.handles = []

    def capture(self):
        handle = CaptureHandle(self)
        self.handles.append(handle)
        QTimer.singleShot(0, lambda: handle._complete(CaptureCompleted(self.frame)))
        return handle


def test_real_worker_returns_reviewable_context_through_question_controller(qt_app, monkeypatch):
    image = QImage(str(Path(__file__).parent / "assets" / "synthetic_world.png"))
    assert not image.isNull()
    if sys.platform == "win32":
        # Match the real desktop Qt platform; pytest's offscreen override makes
        # RapidOCR return empty output inside the child process on Windows.
        monkeypatch.setenv("QT_QPA_PLATFORM", "windows")
    frame = ImageFrame(image, image.rect())
    capture = ImmediateCapture(frame)
    ocr = OCRService(request_timeout_ms=30000)
    controller = QuestionController(capture, ocr)
    review = QSignalSpy(controller.review_ready)
    recognized = QSignalSpy(ocr.result_ready)
    stopped = QSignalSpy(ocr.stopped)

    task_id = controller.begin_capture()
    assert review.wait(45000)
    assert review.at(0)[0] == str(task_id)
    assert review.at(0)[1].source_task_id == task_id
    assert isinstance(review.at(0)[1].text, str)
    assert recognized.count() == 1
    result = recognized.at(0)[1]
    assert result.items
    assert "\n".join(item.text for item in result.items) == result.text
    assert all(0.0 <= item.score <= 1.0 for item in result.items)
    if sys.platform == "win32":
        assert "WORLD" in review.at(0)[1].text
    assert review.at(0)[1].quality_warning is None

    controller.shutdown()
    ocr.shutdown()
    assert stopped.wait(5000)


def test_real_worker_low_score_and_empty_results_remain_distinct_and_reap(qt_app, monkeypatch):
    if sys.platform == "win32":
        monkeypatch.setenv("QT_QPA_PLATFORM", "windows")
    low_image = QImage(str(Path(__file__).parent / "assets" / "synthetic_mixed_scores.png"))
    assert not low_image.isNull()
    blank_image = QImage(800, 180, QImage.Format.Format_RGB32)
    blank_image.fill(0xFFFFFFFF)
    capture = ImmediateCapture(ImageFrame(low_image, low_image.rect()))
    ocr = OCRService(request_timeout_ms=30000)
    controller = QuestionController(capture, ocr)
    review = QSignalSpy(controller.review_ready)
    recognized = QSignalSpy(ocr.result_ready)
    no_text = QSignalSpy(controller.no_text_detected)
    stopped = QSignalSpy(ocr.stopped)

    low_task = controller.begin_capture()
    assert review.wait(45000)
    low_draft = review.at(0)[1]
    assert review.at(0)[0] == str(low_task)
    assert low_draft.text
    assert low_draft.quality_warning == "low_confidence"
    assert recognized.count() == 1
    items = recognized.at(0)[1].items
    assert len(items) >= 2
    assert min(item.score for item in items) < 0.98
    assert max(item.score for item in items) >= 0.98
    assert low_draft.text == recognized.at(0)[1].structured_text
    assert recognized.at(0)[1].text == "\n".join(item.text for item in items)

    capture.frame = ImageFrame(blank_image, blank_image.rect())
    empty_task = controller.begin_capture()
    previous_review_count = review.count()
    assert review.wait(45000)
    assert review.count() == previous_review_count + 1
    assert no_text.count() == 1
    assert review.at(previous_review_count)[0] == str(empty_task)
    assert review.at(previous_review_count)[1].text == ""
    assert no_text.at(0)[0] == str(empty_task)
    assert controller.state.name == "REVIEW_REQUIRED"

    controller.shutdown()
    ocr.shutdown()
    assert stopped.wait(5000)


def test_structured_result_crosses_qprocess_into_review_draft(qt_app, tmp_path):
    image = QImage(16, 12, QImage.Format.Format_RGB32)
    image.fill(0xFFFFFFFF)
    frame = ImageFrame(image, image.rect())
    worker = tmp_path / "structured_worker.py"
    worker.write_text(
        "import json, sys\n"
        "def emit(value): print(json.dumps(value), flush=True)\n"
        "emit({'v': 1, 'type': 'ready'})\n"
        "for line in sys.stdin:\n"
        " msg = json.loads(line)\n"
        " if msg['type'] == 'shutdown': emit({'v': 1, 'type': 'stopped'}); break\n"
        " if msg['type'] == 'recognize':\n"
        "  emit({'v': 1, 'type': 'result', 'id': msg['id'],\n"
        "       'text': '原始行顺序', 'structured_text': '按版式阅读的草稿',\n"
        "       'items': [{'text': '原始行顺序', 'score': 0.88}]})\n",
        encoding="utf-8",
    )
    capture = ImmediateCapture(frame)
    ocr = OCRService(worker_program=sys.executable, worker_args=["-u", str(worker)])
    controller = QuestionController(capture, ocr)
    review = QSignalSpy(controller.review_ready)
    result_ready = QSignalSpy(ocr.result_ready)

    task_id = controller.begin_capture()

    assert review.wait(5000)
    assert result_ready.count() == 1
    result = result_ready.at(0)[1]
    assert review.at(0)[0] == str(task_id)
    assert result.task_id == task_id
    assert result.text == "原始行顺序"
    assert result.items[0].score == 0.88
    assert review.at(0)[1].text == "按版式阅读的草稿"

    stopped = QSignalSpy(ocr.stopped)
    controller.shutdown()
    ocr.shutdown()
    assert stopped.wait(5000)
    assert ocr.process_id == 0
