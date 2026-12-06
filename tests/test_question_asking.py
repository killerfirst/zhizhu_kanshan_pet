from uuid import uuid4

from kanshan_pet.application.ports import CaptureCompleted, ImageFrame
from kanshan_pet.application.question_controller import QuestionController
from kanshan_pet.domain.intent_advice import Intent, compose_question_text
from kanshan_pet.domain.question import Answer, OCRResult, QuestionContext
from kanshan_pet.domain.task import TaskState
from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QImage


class CaptureHandle(QObject):
    completed = Signal(object)

    def cancel(self):
        return True


class Capture:
    def __init__(self):
        self.handles = []

    def capture(self):
        handle = CaptureHandle()
        self.handles.append(handle)
        return handle

    def shutdown(self):
        pass


class OCR(QObject):
    result_ready = Signal(str, object)
    failed = Signal(str, object)

    def recognize(self, task_id, _frame):
        pass

    def cancel(self, _task_id):
        pass


class Knowledge(QObject):
    answer_ready = Signal(str, object)
    failed = Signal(str, object)

    def __init__(self):
        super().__init__()
        self.requests = []
        self.cancelled = []

    def ask(self, context, task_id=None):
        self.requests.append((context, task_id))
        return True

    def cancel(self, task_id):
        self.cancelled.append(str(task_id))
        return True


def _review_ready(controller, capture, ocr):
    task_id = controller.begin_capture()
    frame = ImageFrame(QImage(2, 2, QImage.Format.Format_RGB32), QRect(0, 0, 2, 2))
    capture.handles[-1].completed.emit(CaptureCompleted(frame))
    ocr.result_ready.emit(str(task_id), OCRResult(task_id=task_id, text="recognized draft"))
    return task_id


def _setup(*, long_wait_after_ms=30_000):
    capture = Capture()
    ocr = OCR()
    knowledge = Knowledge()
    controller = QuestionController(
        capture,
        ocr,
        knowledge_client=knowledge,
        long_wait_after_ms=long_wait_after_ms,
    )
    return controller, capture, ocr, knowledge


def test_only_current_review_task_can_be_confirmed(qt_app):
    controller, capture, ocr, knowledge = _setup()

    assert (
        controller.confirm_and_ask(uuid4(), QuestionContext(source_task_id=uuid4(), text="q"))
        is False
    )
    task_id = _review_ready(controller, capture, ocr)
    context = QuestionContext(source_task_id=task_id, text="  edited question  ")

    assert controller.confirm_and_ask(task_id, context) is True
    assert len(knowledge.requests) == 1
    assert knowledge.requests[0][0].text == "edited question"
    assert knowledge.requests[0][1] == task_id
    assert controller.state is TaskState.ASK_PENDING
    assert controller.confirm_and_ask(task_id, context) is False
    assert len(knowledge.requests) == 1


def test_current_answer_becomes_terminal_answer_ready(qt_app):
    controller, capture, ocr, knowledge = _setup()
    task_id = _review_ready(controller, capture, ocr)
    context = QuestionContext(source_task_id=task_id, text="confirmed question")
    ready = []
    controller.answer_ready.connect(lambda received_id, answer: ready.append((received_id, answer)))
    controller.confirm_and_ask(task_id, context)

    knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="valid answer"))

    assert controller.state is TaskState.ANSWER_READY
    assert controller.state.is_terminal
    assert ready == [(str(task_id), Answer(task_id=task_id, text="valid answer"))]


def test_cancel_and_new_capture_discard_late_answer(qt_app):
    controller, capture, ocr, knowledge = _setup()
    old_task = _review_ready(controller, capture, ocr)
    controller.confirm_and_ask(
        old_task, QuestionContext(source_task_id=old_task, text="old question")
    )

    new_task = controller.begin_capture()
    ready = []
    controller.answer_ready.connect(lambda *args: ready.append(args))
    knowledge.answer_ready.emit(str(old_task), Answer(task_id=old_task, text="stale"))

    assert knowledge.cancelled == [str(old_task)]
    assert controller.task_id == new_task
    assert controller.state is TaskState.CAPTURING
    assert ready == []


def test_provider_failure_is_reported_for_current_task(qt_app):
    controller, capture, ocr, knowledge = _setup()
    task_id = _review_ready(controller, capture, ocr)
    context = QuestionContext(source_task_id=task_id, text="confirmed question")
    failures = []
    controller.failed.connect(lambda received_id, error: failures.append((received_id, error)))
    controller.confirm_and_ask(task_id, context)

    error = RuntimeError("safe synthetic failure")
    knowledge.failed.emit(str(task_id), error)

    assert controller.state is TaskState.FAILED
    assert failures == [(str(task_id), error)]


def test_failed_review_can_retry_with_newly_composed_text_and_reject_late_answer(qt_app):
    controller, capture, ocr, knowledge = _setup()
    task_id = _review_ready(controller, capture, ocr)
    first = QuestionContext(
        source_task_id=task_id,
        text=compose_question_text("原材料", Intent.SIMPLE_EXPLAIN, "第一个问题"),
    )
    assert knowledge.requests == []
    assert controller.confirm_and_ask(task_id, first)
    knowledge.failed.emit(str(task_id), RuntimeError("synthetic failure"))
    assert controller.state is TaskState.FAILED

    retried = QuestionContext(
        source_task_id=task_id,
        text=compose_question_text("已修改材料", Intent.CHECK, "第二个问题"),
    )
    assert controller.confirm_and_ask(task_id, retried)
    assert [context.text for context, _ in knowledge.requests] == [first.text, retried.text]
    assert not controller.confirm_and_ask(task_id, retried)
    assert len(knowledge.requests) == 2

    new_task = controller.begin_capture()
    ready = []
    controller.answer_ready.connect(lambda *args: ready.append(args))
    knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="stale"))
    assert controller.task_id == new_task
    assert ready == []


def test_shutdown_cancels_in_flight_knowledge_request(qt_app):
    controller, capture, ocr, knowledge = _setup()
    task_id = _review_ready(controller, capture, ocr)
    controller.confirm_and_ask(
        task_id, QuestionContext(source_task_id=task_id, text="confirmed question")
    )

    controller.shutdown()

    assert controller.state is TaskState.CANCELLED
    assert knowledge.cancelled == [str(task_id)]


def test_long_wait_prompts_user_once_and_continue_keeps_same_request(qt_app):
    from PySide6.QtTest import QSignalSpy

    controller, capture, ocr, knowledge = _setup(long_wait_after_ms=10)
    task_id = _review_ready(controller, capture, ocr)
    prompts = QSignalSpy(controller.long_wait_prompt)
    resolved = QSignalSpy(controller.long_wait_resolved)
    controller.confirm_and_ask(
        task_id, QuestionContext(source_task_id=task_id, text="confirmed question")
    )

    assert prompts.wait(1000)
    assert prompts.count() == 1
    assert prompts.at(0) == [str(task_id)]
    assert controller.continue_wait(task_id) is True
    assert controller.continue_wait(task_id) is False

    assert resolved.count() == 1
    assert resolved.at(0) == [str(task_id)]
    assert controller.state is TaskState.ASK_PENDING
    assert len(knowledge.requests) == 1
    assert knowledge.cancelled == []


def test_stopping_after_long_wait_cancels_current_request(qt_app):
    from PySide6.QtTest import QSignalSpy

    controller, capture, ocr, knowledge = _setup(long_wait_after_ms=10)
    task_id = _review_ready(controller, capture, ocr)
    prompts = QSignalSpy(controller.long_wait_prompt)
    controller.confirm_and_ask(
        task_id, QuestionContext(source_task_id=task_id, text="confirmed question")
    )

    assert prompts.wait(1000)
    assert controller.cancel(task_id) is True

    assert controller.state is TaskState.CANCELLED
    assert knowledge.cancelled == [str(task_id)]


def test_answer_before_soft_threshold_cancels_long_wait_timer(qt_app):
    controller, capture, ocr, knowledge = _setup()
    task_id = _review_ready(controller, capture, ocr)
    controller.confirm_and_ask(
        task_id, QuestionContext(source_task_id=task_id, text="confirmed question")
    )

    knowledge.answer_ready.emit(str(task_id), Answer(task_id=task_id, text="answer"))

    assert controller.state is TaskState.ANSWER_READY
    assert not controller._long_wait_timer.isActive()


def test_new_capture_cancels_old_long_wait_lifecycle(qt_app):
    controller, capture, ocr, knowledge = _setup(long_wait_after_ms=10_000)
    old_task = _review_ready(controller, capture, ocr)
    controller.confirm_and_ask(
        old_task, QuestionContext(source_task_id=old_task, text="confirmed question")
    )

    new_task = controller.begin_capture()

    assert new_task != old_task
    assert not controller._long_wait_timer.isActive()
    assert knowledge.cancelled == [str(old_task)]
    assert controller.continue_wait(old_task) is False


def test_follow_up_keeps_confirmed_context_and_discards_late_responses(qt_app):
    controller, capture, ocr, knowledge = _setup()
    session = _review_ready(controller, capture, ocr)
    turns = []
    controller.turn_completed.connect(lambda _session, turn: turns.append(turn))
    controller.confirm_and_ask(
        session, QuestionContext(source_task_id=session, text="已确认材料", material="已确认材料")
    )
    knowledge.answer_ready.emit(str(session), Answer(task_id=session, text="首轮回答"))
    preview = controller.preview_follow_up(session, "补充定义")
    assert "已确认材料" in preview and "首轮回答" in preview
    assert len(knowledge.requests) == 1
    assert controller.ask_follow_up(session, "补充定义")
    assert knowledge.requests[-1][0].text == preview
    cancelled_id = knowledge.requests[-1][1]
    assert controller.cancel(session)
    assert controller.state is TaskState.ANSWER_READY
    assert knowledge.cancelled[-1] == str(cancelled_id)
    assert controller.ask_follow_up(session, "补充定义")
    current_id = knowledge.requests[-1][1]
    assert current_id != cancelled_id
    knowledge.answer_ready.emit(str(cancelled_id), Answer(task_id=cancelled_id, text="过期回答"))
    assert controller.state is TaskState.ASK_PENDING
    knowledge.answer_ready.emit(str(current_id), Answer(task_id=current_id, text="正确回答"))
    assert [turn.answer for turn in turns] == ["首轮回答", "正确回答"]
    assert "正确回答" in controller.preview_follow_up(session, "给例子")
    assert controller.ask_follow_up(session, "给例子")
    old_request = knowledge.requests[-1][1]
    controller.begin_capture()
    knowledge.answer_ready.emit(str(old_request), Answer(task_id=old_request, text="旧会话回答"))
    assert controller.state is TaskState.CAPTURING
    assert len(turns) == 2


def test_follow_up_failure_allows_retry_and_keeps_all_completed_turns(qt_app):
    controller, capture, ocr, knowledge = _setup()
    session = _review_ready(controller, capture, ocr)
    controller.confirm_and_ask(session, QuestionContext(source_task_id=session, text="解释概率"))
    knowledge.answer_ready.emit(str(session), Answer(task_id=session, text="首轮回答"))
    assert controller.ask_follow_up(session, "可以展开吗？")
    failed_id = knowledge.requests[-1][1]
    knowledge.failed.emit(str(failed_id), RuntimeError("synthetic failure"))
    assert controller.state is TaskState.ANSWER_READY
    assert controller.can_follow_up
    for i in range(25):
        assert controller.ask_follow_up(session, f"问题 {i + 1}")
        assert not controller.can_follow_up
        assert not controller.ask_follow_up(session, "不要重复发送")
        request_id = knowledge.requests[-1][1]
        knowledge.answer_ready.emit(
            str(request_id), Answer(task_id=request_id, text=f"第{i + 1}次中文回答" * 150)
        )
    assert controller.can_follow_up
    assert len(controller.conversation_turns) == 26
    assert controller.conversation_turns[0].answer == "首轮回答"
    assert controller.conversation_turns[-1].question == "问题 25"
    assert len({request_id for _, request_id in knowledge.requests}) == 27
    payload = controller.preview_follow_up(session, "下一次")
    assert "问题 25" in payload and "第25次中文回答" in payload
    assert "解释概率" in payload and "下一次" in payload
    assert len(payload) <= 4000


def test_fast_follow_up_escalates_only_when_deep_request_succeeds(qt_app):
    from kanshan_pet.domain.conversation import DEEP_EXPLANATION_PROMPT

    controller, capture, ocr, knowledge = _setup()
    session = _review_ready(controller, capture, ocr)
    assert controller.confirm_and_ask(
        session, QuestionContext(source_task_id=session, text="材料", answer_mode="fast")
    )

    def complete():
        _, request_id = knowledge.requests[-1]
        knowledge.answer_ready.emit(str(request_id), Answer(task_id=request_id, text="answer"))

    assert knowledge.requests[-1][0].answer_mode == "fast"
    complete()
    assert controller.ask_follow_up(session, "看不懂")
    assert knowledge.requests[-1][0].answer_mode == "fast"
    complete()
    assert controller.ask_follow_up(session, DEEP_EXPLANATION_PROMPT)
    assert knowledge.requests[-1][0].answer_mode == "deep"
    assert controller.cancel(session)
    assert controller.ask_follow_up(session, "举个例子")
    assert knowledge.requests[-1][0].answer_mode == "fast"
    complete()
    assert controller.ask_follow_up(session, DEEP_EXPLANATION_PROMPT)
    assert knowledge.requests[-1][0].answer_mode == "deep"
    complete()
    assert controller.ask_follow_up(session, "继续")
    assert knowledge.requests[-1][0].answer_mode == "deep"
    complete()
    next_session = _review_ready(controller, capture, ocr)
    assert controller.confirm_and_ask(
        next_session, QuestionContext(source_task_id=next_session, text="新问题")
    )
    assert knowledge.requests[-1][0].answer_mode is None


def test_answer_mode_reflects_last_completed_answer_for_display(qt_app):
    from kanshan_pet.domain.conversation import DEEP_EXPLANATION_PROMPT

    controller, capture, ocr, knowledge = _setup()
    assert controller.answer_mode is None

    session = _review_ready(controller, capture, ocr)
    assert controller.confirm_and_ask(
        session, QuestionContext(source_task_id=session, text="材料", answer_mode="fast")
    )
    assert controller.answer_mode is None
    knowledge.answer_ready.emit(str(session), Answer(task_id=session, text="简答"))
    assert controller.answer_mode == "fast"

    assert controller.ask_follow_up(session, DEEP_EXPLANATION_PROMPT)
    request_id = knowledge.requests[-1][1]
    knowledge.answer_ready.emit(str(request_id), Answer(task_id=request_id, text="深入"))
    assert controller.answer_mode == "deep"

    controller.begin_capture()
    assert controller.answer_mode is None
