from uuid import uuid4

from kanshan_pet.application.app_controller import AppController
from kanshan_pet.domain.question import QuestionContext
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


class FakeHistoryController(QObject):
    shutdown_complete = Signal()
    completed = Signal(str, str, object)
    operation_failed = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.saved = []
        self.closed = 0

    def save_screenshot(self, image):
        self.saved.append(image)

    def shutdown(self):
        self.closed += 1
        self.shutdown_complete.emit()


class FakeKnowledgeClient(QObject):
    answer_ready = Signal(str, object)
    failed = Signal(str, object)
    closed = Signal()

    def __init__(self, *, auto_close=True):
        super().__init__()
        self.started = 0
        self.closes = 0
        self.auto_close = auto_close

    def start(self):
        self.started += 1

    def ask(self, *_args):
        return True

    def cancel(self, *_args):
        return True

    def close(self):
        self.closes += 1
        if self.auto_close:
            self.closed.emit()


def test_app_controller_owns_and_closes_application_services_once(qt_app):
    capture = FakeCaptureService()
    ocr = FakeOCRService()
    history = FakeHistoryController()
    knowledge = FakeKnowledgeClient()
    app = AppController(
        capture_service=capture,
        ocr_service=ocr,
        history_controller=history,
        knowledge_client=knowledge,
    )

    app.start()
    app.start()
    app.shutdown()
    app.shutdown()

    assert ocr.started == 0
    assert capture.closed == 1
    assert ocr.closed == 1
    assert history.closed == 1
    assert knowledge.started == 1
    assert knowledge.closes == 1


def test_app_controller_shutdown_waits_for_history_and_ocr(qt_app):
    class DelayedHistory(FakeHistoryController):
        def shutdown(self):
            self.closed += 1

    history = DelayedHistory()
    knowledge = FakeKnowledgeClient(auto_close=False)
    app = AppController(
        capture_service=FakeCaptureService(),
        ocr_service=FakeOCRService(),
        history_controller=history,
        knowledge_client=knowledge,
    )
    completed = []
    app.shutdown_complete.connect(lambda: completed.append(True))
    app.shutdown()
    assert completed == []
    history.shutdown_complete.emit()
    assert completed == []
    knowledge.closed.emit()
    assert completed == [True]


def test_app_controller_forwards_current_no_text_feedback_signal(qt_app):
    app = AppController(
        capture_service=FakeCaptureService(),
        ocr_service=FakeOCRService(),
        history_controller=FakeHistoryController(),
        knowledge_client=FakeKnowledgeClient(),
    )
    received = []
    app.no_text_detected.connect(received.append)

    app.question_controller.no_text_detected.emit("current-task")

    assert received == ["current-task"]
    app.shutdown()


def test_app_controller_exposes_question_confirmation_and_answer_signal(qt_app):
    knowledge = FakeKnowledgeClient()
    app = AppController(
        capture_service=FakeCaptureService(),
        ocr_service=FakeOCRService(),
        history_controller=FakeHistoryController(),
        knowledge_client=knowledge,
    )
    received = []
    app.answer_ready.connect(lambda *args: received.append(args))

    context = QuestionContext(source_task_id=uuid4(), text="question")
    assert app.confirm_question(context) is False
    app.question_controller.answer_ready.emit("task", "answer")

    assert received == [("task", "answer")]
    app.shutdown()


def test_app_controller_relays_long_wait_prompt_and_continue_acknowledgement(qt_app):
    app = AppController(
        capture_service=FakeCaptureService(),
        ocr_service=FakeOCRService(),
        history_controller=FakeHistoryController(),
        knowledge_client=FakeKnowledgeClient(),
    )
    prompts = []
    resolved = []
    app.long_wait_prompt.connect(prompts.append)
    app.long_wait_resolved.connect(resolved.append)

    app.question_controller.long_wait_prompt.emit("current-task")
    app.question_controller.long_wait_resolved.emit("current-task")

    assert prompts == ["current-task"]
    assert resolved == ["current-task"]
    app.shutdown()
