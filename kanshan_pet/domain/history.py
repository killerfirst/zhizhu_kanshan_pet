"""Domain values for locally archived screenshots."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath


@dataclass(frozen=True, slots=True)
class ScreenshotId:
    value: str

    def __post_init__(self) -> None:
        if not self.value or self.value.strip() != self.value:
            raise ValueError("screenshot id must be non-empty")


@dataclass(frozen=True, slots=True)
class ScreenshotHistoryItem:
    id: ScreenshotId
    created_at: datetime
    relative_path: str
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.created_at.tzinfo is None or self.created_at.utcoffset() != UTC.utcoffset(
            self.created_at
        ):
            raise ValueError("created_at must be a UTC timestamp")
        path = PurePosixPath(self.relative_path)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("relative_path must be a safe relative path")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("image dimensions must be positive")
