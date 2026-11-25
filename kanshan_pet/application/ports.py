"""Application boundary values shared with infrastructure and Qt adapters."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage

from kanshan_pet.domain.history import ScreenshotHistoryItem, ScreenshotId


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
        self, image: QImage, captured_at: datetime | None = None
    ) -> ScreenshotId: ...

    def list_screenshots(self, limit: int = 100) -> tuple[ScreenshotHistoryItem, ...]: ...

    def load_original(self, screenshot_id: ScreenshotId) -> QImage | None: ...

    def delete_screenshot(self, screenshot_id: ScreenshotId) -> bool: ...

    def close(self) -> None: ...
