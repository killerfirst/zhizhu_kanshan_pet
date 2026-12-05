"""Application boundary values shared with infrastructure and Qt adapters."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

from kanshan_pet.domain.history import (
    KnowledgeNote,
    NoteMatch,
    QuestionTurn,
    ScreenshotHistoryItem,
    ScreenshotId,
)


@dataclass(frozen=True)
class ImageFrame:
    """Copied in-process capture image and its screen coordinate metadata."""

    image: QImage
    screen_geometry: QRect

    def __post_init__(self) -> None:
        if self.image.isNull():
            raise ValueError("image frame must contain a valid image")
        object.__setattr__(self, "image", self.image.copy())
        object.__setattr__(self, "screen_geometry", QRect(self.screen_geometry))


@dataclass(frozen=True)
class CaptureCompleted:
    frame: ImageFrame


@dataclass(frozen=True)
class CaptureCancelled:
    pass


@dataclass(frozen=True)
class CaptureFailure:
    message: str


class HistoryRepository(Protocol):
    """Application port for screenshot metadata and its corresponding original."""

    def save_screenshot(
        self,
        image: QImage,
        captured_at: datetime | None = None,
        screenshot_id: ScreenshotId | None = None,
    ) -> ScreenshotId: ...

    def list_screenshots(
        self, limit: int = 100, query: str = ""
    ) -> tuple[ScreenshotHistoryItem, ...]: ...

    def load_original(self, screenshot_id: ScreenshotId) -> QImage | None: ...

    def delete_screenshot(self, screenshot_id: ScreenshotId) -> bool: ...

    def delete_all_screenshots(self) -> int: ...

    def save_turn(self, screenshot_id: ScreenshotId, turn: QuestionTurn) -> None: ...

    def load_turns(self, screenshot_id: ScreenshotId) -> tuple[QuestionTurn, ...]: ...

    def has_note(self, source_digest: str) -> bool: ...

    def save_note(self, note_id: str, text: str, source_digest: str) -> None: ...

    def list_notes(self) -> tuple[KnowledgeNote, ...]: ...

    def search_notes(self, query: str) -> tuple[NoteMatch, ...]: ...

    def delete_note(self, note_id: str) -> bool: ...

    def close(self) -> None: ...
