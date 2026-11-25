"""Task identifiers and lifecycle states shared by application use cases."""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

TaskId = UUID


class TaskState(StrEnum):
    IDLE = "idle"
    CAPTURING = "capturing"
    OCR_PENDING = "ocr_pending"
    REVIEW_REQUIRED = "review_required"
    ASK_PENDING = "ask_pending"
    ANSWER_READY = "answer_ready"
    CANCELLED = "cancelled"
    FAILED = "failed"

    @property
    def is_terminal(self) -> bool:
        return self in {TaskState.ANSWER_READY, TaskState.CANCELLED, TaskState.FAILED}
