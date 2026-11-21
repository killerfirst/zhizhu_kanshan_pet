"""Application boundary values shared with infrastructure and Qt adapters."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QRect
from PySide6.QtGui import QImage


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
