"""Coordinate one active capture/OCR/review flow by task ID."""

from __future__ import annotations

from uuid import uuid4

from PySide6.QtCore import QObject, QTimer, Signal

from kanshan_pet.application.ports import (
    CaptureCancelled,
    CaptureCompleted,
    CaptureFailure,
)
from kanshan_pet.domain.conversation import DEEP_EXPLANATION_PROMPT, follow_up_text
from kanshan_pet.domain.history import QuestionTurn
from kanshan_pet.domain.question import (
    Answer,
    AnswerMode,
    KnowledgeError,
    NoRecognizedText,
    OCRResult,
    QuestionContext,
    QuestionContextBuilder,
    QuestionContextDraft,
)
from kanshan_pet.domain.task import TaskId, TaskState


class QuestionController(QObject):
    state_changed = Signal(str, object)
    review_ready = Signal(str, object)
    no_text_detected = Signal(str)
    failed = Signal(str, object)
    capture_completed = Signal(str, object)
    answer_ready = Signal(str, object)
    long_wait_prompt = Signal(str)
    long_wait_resolved = Signal(str)
    turn_completed = Signal(str, object)
    follow_up_status = Signal(str)

    def __init__(
        self,
        capture_service,
        ocr_service,
        parent: QObject | None = None,
        *,
        knowledge_client=None,
        long_wait_after_ms: int = 30_000,
    ) -> None:
        super().__init__(parent)
        self._capture_service = capture_service
        self._ocr_service = ocr_service
        self._knowledge_client = knowledge_client
        self._task_id: TaskId | None = None
        self._state = TaskState.IDLE
        self._confirmed_context = None
        self._request_id: TaskId | None = None
        self._last_answer_mode: AnswerMode | None = None
        self._request_mode: AnswerMode | None = None
        self._turns: list[QuestionTurn] = []
        self._follow_up = ""
        self._capture_handle = None
        self._closed = False
        self._waiting_for_choice = False
        self._long_wait_timer = QTimer(self)
        self._long_wait_timer.setSingleShot(True)
        self._long_wait_timer.setInterval(long_wait_after_ms)
        self._long_wait_timer.timeout.connect(self._on_long_wait_timeout)
        ocr_service.result_ready.connect(self._on_ocr_result)
        ocr_service.failed.connect(self._on_ocr_failed)
        if knowledge_client is not None:
            knowledge_client.answer_ready.connect(self._on_knowledge_answer)
            knowledge_client.failed.connect(self._on_knowledge_failed)

    @property
    def task_id(self) -> TaskId | None:
        return self._task_id

    @property
    def state(self) -> TaskState:
        return self._state

    @property
    def can_follow_up(self) -> bool:
        return (
            not self._closed
            and self._knowledge_client is not None
            and bool(self._turns)
            and self._confirmed_context is not None
            and self._state is TaskState.ANSWER_READY
            and not self.follow_up_pending
        )

    @property
    def conversation_turns(self) -> tuple[QuestionTurn, ...]:
        return tuple(self._turns)

    @property
    def confirmed_text(self) -> str:
        return self._confirmed_context.text if self._confirmed_context is not None else ""

    @property
    def answer_mode(self) -> AnswerMode | None:
        """Mode of the most recently completed answer, for display routing."""
        return self._last_answer_mode

    @property
    def pending_follow_up(self) -> str:
        return self._follow_up

    @property
    def follow_up_pending(self) -> bool:
        return bool(self._follow_up)

    def preview_follow_up(self, task_id: TaskId, question: str) -> str:
        if task_id != self._task_id or not self.can_follow_up:
            raise ValueError("当前会话无法继续追问。")
        return follow_up_text(self._confirmed_context.text, tuple(self._turns), question)

    def ask_follow_up(self, task_id: TaskId, question: str) -> bool:
        try:
            text = self.preview_follow_up(task_id, question)
        except ValueError as exc:
            self.follow_up_status.emit(str(exc))
            return False
        self._follow_up = question.strip()
        mode = (
            "deep"
            if self._follow_up in (DEEP_EXPLANATION_PROMPT, "深入解释")
            else self._last_answer_mode
        )
        self.follow_up_status.emit("正在等待追问回答…")
        return self._send(
            QuestionContext(source_task_id=task_id, text=text, answer_mode=mode), uuid4()
        )

    def begin_capture(self) -> TaskId:
        if self._closed:
            raise RuntimeError("question controller is closed")
        self._invalidate_current()
        self._confirmed_context = None
        self._last_answer_mode = None
        self._request_mode = None
        self._turns.clear()
        self._follow_up = ""
        task_id = uuid4()
        self._task_id = task_id
        self._set_state(TaskState.CAPTURING)
        handle = self._capture_service.capture()
        self._capture_handle = handle
        handle.completed.connect(lambda result, current=task_id: self._on_capture(current, result))
        return task_id

    def cancel(self, task_id: TaskId) -> bool:
        if task_id != self._task_id or self._state.is_terminal:
            return False
        request_id, self._request_id = self._request_id, None
        if self._follow_up:
            self._finish_follow_up("已取消追问，可以继续提问。")
            self._knowledge_client.cancel(request_id)
            return True
        self._set_state(TaskState.CANCELLED)
        if self._capture_handle is not None:
            self._capture_handle.cancel()
            self._capture_handle = None
        self._ocr_service.cancel(str(task_id))
        if request_id is not None:
            self._knowledge_client.cancel(request_id)
        return True

    def continue_wait(self, task_id: TaskId) -> bool:
        if (
            task_id != self._task_id
            or self._state is not TaskState.ASK_PENDING
            or not self._waiting_for_choice
        ):
            return False
        self._waiting_for_choice = False
        self.long_wait_resolved.emit(str(task_id))
        return True

    def confirm_and_ask(self, task_id: TaskId, context: QuestionContext) -> bool:
        retrying = self._state is TaskState.FAILED and self._confirmed_context is not None
        if (
            self._closed
            or self._knowledge_client is None
            or task_id != self._task_id
            or context.source_task_id != task_id
            or self._state is not TaskState.REVIEW_REQUIRED
            and not retrying
        ):
            return False
        self._confirmed_context = context.model_copy()
        return self._send(self._confirmed_context, uuid4() if retrying else task_id)

    def _send(self, context: QuestionContext, request_id: TaskId) -> bool:
        self._request_id = request_id
        self._request_mode = context.answer_mode
        self._set_state(TaskState.ASK_PENDING)
        if not self._knowledge_client.ask(context, request_id):
            self._on_knowledge_failed(
                str(request_id),
                KnowledgeError("client_unavailable", "知识服务暂不可用。", True),
            )
            return False
        if self._state is TaskState.ASK_PENDING:
            self._long_wait_timer.start()
        return True

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._task_id is not None and not self._state.is_terminal:
            self.cancel(self._task_id)

    def _invalidate_current(self) -> None:
        self._stop_long_wait()
        old_id = self._task_id
        request_id, self._request_id = self._request_id, None
        if old_id is None or self._state.is_terminal:
            return
        self._task_id = None
        if self._capture_handle is not None:
            self._capture_handle.cancel()
            self._capture_handle = None
        self._ocr_service.cancel(str(old_id))
        if request_id is not None:
            self._knowledge_client.cancel(request_id)

    def _on_capture(self, task_id: TaskId, result: object) -> None:
        if not self._is_current(str(task_id), TaskState.CAPTURING):
            return
        self._capture_handle = None
        if isinstance(result, CaptureCancelled):
            self._set_state(TaskState.CANCELLED)
        elif isinstance(result, CaptureFailure):
            self._fail(task_id, result)
        elif isinstance(result, CaptureCompleted):
            self.capture_completed.emit(str(task_id), result.frame)
            if not self._is_current(str(task_id), TaskState.CAPTURING):
                return
            self._set_state(TaskState.OCR_PENDING)
            if not self._is_current(str(task_id), TaskState.OCR_PENDING):
                return
            accepted = self._ocr_service.recognize(str(task_id), result.frame)
            if accepted is False and self._is_current(str(task_id), TaskState.OCR_PENDING):
                self._fail(task_id, RuntimeError("OCR worker is unavailable"))
        else:
            self._fail(task_id, RuntimeError("capture returned an unknown result"))

    def _on_ocr_result(self, received_id: str, result: OCRResult) -> None:
        if not self._is_current(received_id, TaskState.OCR_PENDING):
            return
        no_text = False
        try:
            draft = QuestionContextBuilder.build(result)
        except NoRecognizedText:
            draft = QuestionContextDraft(source_task_id=self._task_id, text="")
            no_text = True
        self._set_state(TaskState.REVIEW_REQUIRED)
        if no_text:
            self.no_text_detected.emit(str(self._task_id))
        self.review_ready.emit(str(self._task_id), draft)

    def _on_ocr_failed(self, received_id: str, error: object) -> None:
        if self._is_current(received_id, TaskState.OCR_PENDING):
            self._fail(self._task_id, error)

    def _on_knowledge_answer(self, received_id: str, answer: Answer) -> None:
        if not self._is_current_request(received_id):
            return
        if answer.task_id != self._request_id:
            self._on_knowledge_failed(
                received_id,
                KnowledgeError("invalid_service_response", "知识服务返回了无法识别的回答。"),
            )
            return
        self._request_id = None
        self._last_answer_mode = self._request_mode
        context = self._confirmed_context
        turn = (
            QuestionTurn(self._follow_up, answer.text)
            if self._follow_up
            else QuestionTurn(
                context.question
                or (context.text if not context.material and not context.intent else ""),
                answer.text,
                context.material,
                context.intent,
            )
        )
        self._turns.append(turn)
        task_id = self._task_id
        self.turn_completed.emit(str(task_id), turn)
        self._finish_follow_up("")
        self.answer_ready.emit(str(task_id), Answer(task_id=task_id, text=answer.text))

    def _on_knowledge_failed(self, received_id: str, error: object) -> None:
        if not self._is_current_request(received_id):
            return
        self._request_id = None
        if self._follow_up:
            message = str(error) if isinstance(error, KnowledgeError) else "知识服务暂不可用。"
            self._finish_follow_up(f"追问失败。{message} 可以重新发送。")
        else:
            self._fail(self._task_id, error)

    def _is_current_request(self, received_id: str) -> bool:
        return (
            not self._closed
            and self._request_id is not None
            and received_id == str(self._request_id)
            and self._state is TaskState.ASK_PENDING
        )

    def _finish_follow_up(self, message: str) -> None:
        self._follow_up = ""
        self._set_state(TaskState.ANSWER_READY)
        self.follow_up_status.emit(message)

    def _is_current(self, received_id: str, required_state: TaskState) -> bool:
        return (
            not self._closed
            and self._task_id is not None
            and str(self._task_id) == received_id
            and self._state is required_state
        )

    def _set_state(self, state: TaskState) -> None:
        if state is not TaskState.ASK_PENDING:
            self._stop_long_wait()
        self._state = state
        if self._task_id is not None:
            self.state_changed.emit(str(self._task_id), state)

    def _fail(self, task_id: TaskId | None, error: object) -> None:
        if task_id is None or task_id != self._task_id:
            return
        self._set_state(TaskState.FAILED)
        self.failed.emit(str(task_id), error)

    def _on_long_wait_timeout(self) -> None:
        if self._task_id is None or self._state is not TaskState.ASK_PENDING:
            return
        self._waiting_for_choice = True
        self.long_wait_prompt.emit(str(self._task_id))

    def _stop_long_wait(self) -> None:
        self._long_wait_timer.stop()
        self._waiting_for_choice = False
