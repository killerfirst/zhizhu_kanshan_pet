"""Sanitized errors shared by FastAPI routes and the provider adapter."""

from __future__ import annotations


class KnowledgeServiceError(Exception):
    def __init__(self, code: str, message: str, status_code: int, retryable: bool) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retryable = retryable
