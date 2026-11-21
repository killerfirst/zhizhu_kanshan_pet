"""Coordinate one active capture/OCR/review flow by task ID."""

from __future__ import annotations

from uuid import uuid4

from PySide6.QtCore import QObject, Signal

from kanshan_pet.application.ports import (
    CaptureCancelled,
    CaptureCompleted,
    CaptureFailure,
)
from kanshan_pet.domain.question import (
    NoRecognizedText,
    OCRResult,
    QuestionContextBuilder,
    QuestionContextDraft,
)
from kanshan_pet.domain.task import TaskId, TaskState


class QuestionController(QObject):
    state_changed = Signal(str, object)
    review_ready = Signal(str, object)
    no_text_detected = Signal(str)
    failed = Signal(str, object)

    def __init__(self, capture_service, ocr_service, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._capture_service = capture_service
        self._ocr_service = ocr_service
        self._task_id: TaskId | None = None
        self._state = TaskState.IDLE
        self._capture_handle = None
        self._closed = False
        ocr_service.result_ready.connect(self._on_ocr_result)
        ocr_service.failed.connect(self._on_ocr_failed)

    @property
    def task_id(self) -> TaskId | None:
        return self._task_id

    @property
    def state(self) -> TaskState:
        return self._state

    def begin_capture(self) -> TaskId:
        if self._closed:
            raise RuntimeError("question controller is closed")
        self._invalidate_current()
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
        self._set_state(TaskState.CANCELLED)
        if self._capture_handle is not None:
            self._capture_handle.cancel()
            self._capture_handle = None
        self._ocr_service.cancel(str(task_id))
        return True

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._task_id is not None and not self._state.is_terminal:
            self.cancel(self._task_id)

    def _invalidate_current(self) -> None:
        old_id = self._task_id
        if old_id is None or self._state.is_terminal:
            return
        self._task_id = None
        if self._capture_handle is not None:
            self._capture_handle.cancel()
            self._capture_handle = None
        self._ocr_service.cancel(str(old_id))

    def _on_capture(self, task_id: TaskId, result: object) -> None:
        if task_id != self._task_id or self._state.is_terminal:
            return
        self._capture_handle = None
        if isinstance(result, CaptureCancelled):
            self._set_state(TaskState.CANCELLED)
        elif isinstance(result, CaptureFailure):
            self._fail(task_id, result)
        elif isinstance(result, CaptureCompleted):
            self._set_state(TaskState.OCR_PENDING)
            self._ocr_service.recognize(str(task_id), result.frame)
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

    def _is_current(self, received_id: str, required_state: TaskState) -> bool:
        return (
            self._task_id is not None
            and str(self._task_id) == received_id
            and self._state is required_state
        )

    def _set_state(self, state: TaskState) -> None:
        self._state = state
        if self._task_id is not None:
            self.state_changed.emit(str(self._task_id), state)

    def _fail(self, task_id: TaskId | None, error: object) -> None:
        if task_id is None or task_id != self._task_id:
            return
        self._set_state(TaskState.FAILED)
        self.failed.emit(str(task_id), error)
