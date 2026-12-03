"""Qt-independent question and OCR values."""

from __future__ import annotations

from math import isfinite
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from kanshan_pet.domain.task import TaskId

LOW_CONFIDENCE_THRESHOLD = 0.98
AnswerMode = Literal["fast", "deep"]


class OCRItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    score: float

    @field_validator("text")
    @classmethod
    def require_non_empty_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("OCR item text must not be empty")
        return value

    @field_validator("score")
    @classmethod
    def require_valid_score(cls, value: float) -> float:
        if not isfinite(value) or not 0.0 <= value <= 1.0:
            raise ValueError("OCR item score must be finite and between 0 and 1")
        return value


class OCRResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    task_id: TaskId
    text: str
    structured_text: str = ""
    items: tuple[OCRItem, ...] = ()

    @model_validator(mode="after")
    def items_match_text(self):
        if self.items:
            item_text = "\n".join(item.text for item in self.items)
            if self.text != item_text:
                raise ValueError("OCR result text must match its ordered items")
        return self


class QuestionContextDraft(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    source_task_id: TaskId
    text: str
    quality_warning: Literal["low_confidence", "score_unavailable"] | None = None

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class QuestionContext(QuestionContextDraft):
    material: str = ""
    intent: str = ""
    question: str = ""
    answer_mode: AnswerMode | None = None

    @field_validator("text")
    @classmethod
    def require_non_empty_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question context must not be empty")
        return value

    @field_validator("text")
    @classmethod
    def enforce_service_length(cls, value: str) -> str:
        if len(value) > 4000:
            raise ValueError("question context must not exceed 4000 characters")
        return value


class Answer(BaseModel):
    """A validated answer associated with the question task that requested it."""

    model_config = ConfigDict(frozen=True)

    task_id: TaskId
    text: str

    @field_validator("text")
    @classmethod
    def normalize_answer(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("answer text must not be empty")
        return value


class KnowledgeError(Exception):
    """Sanitized knowledge-service failure suitable for application/UI boundaries."""

    def __init__(self, code: str, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


class NoRecognizedText(ValueError):
    """OCR completed without usable text; the user may type or retry."""


class QuestionContextBuilder:
    """Build an editable draft from the OCR text without inferring a question."""

    @staticmethod
    def build(result: OCRResult) -> QuestionContextDraft:
        text = result.structured_text.strip() or result.text.strip()
        if not text:
            raise NoRecognizedText("OCR produced no text")
        if not result.items:
            quality_warning = "score_unavailable"
        elif any(item.score < LOW_CONFIDENCE_THRESHOLD for item in result.items):
            quality_warning = "low_confidence"
        else:
            quality_warning = None
        return QuestionContextDraft(
            source_task_id=result.task_id,
            text=text,
            quality_warning=quality_warning,
        )
