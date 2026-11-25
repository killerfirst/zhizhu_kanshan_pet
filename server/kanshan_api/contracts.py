"""Stable HTTP contracts for the desktop knowledge service."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

MAX_QUESTION_LENGTH = 4000


class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    question: str

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must not be empty")
        if len(value) > MAX_QUESTION_LENGTH:
            raise ValueError(f"question must not exceed {MAX_QUESTION_LENGTH} characters")
        return value


class AnswerResponse(BaseModel):
    request_id: UUID
    answer: str

    @field_validator("answer")
    @classmethod
    def normalize_answer(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("answer must not be empty")
        return value


class ErrorDetail(BaseModel):
    code: str
    message: str
    retryable: bool


class ErrorResponse(BaseModel):
    error: ErrorDetail
