"""SQLite metadata and lossless PNG persistence for screenshot history."""

from __future__ import annotations

import logging
import os
import re
import sqlite3
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from PySide6.QtGui import QImage

from kanshan_pet.domain.history import ScreenshotHistoryItem, ScreenshotId

logger = logging.getLogger(__name__)
RETENTION = timedelta(days=90)


class SqliteHistoryRepository:
    """Thread-confined repository; construct and use it in one worker thread."""

    def __init__(self, data_dir: Path, *, clock: Callable[[], datetime] | None = None) -> None:
        self._owner_thread = threading.get_ident()
        self._clock = clock or (lambda: datetime.now(UTC))
        self._data_dir = Path(data_dir)
        self._screenshots_dir = self._data_dir / "screenshots"
        self._screenshots_dir.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self._data_dir / "history.sqlite3")
        try:
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute(
                """CREATE TABLE IF NOT EXISTS screenshots (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    relative_path TEXT NOT NULL UNIQUE,
                    width INTEGER NOT NULL CHECK(width > 0),
                    height INTEGER NOT NULL CHECK(height > 0)
                )"""
            )
            self._connection.commit()
            self._recover_files()
            self._prune_expired()
        except Exception:
            self._connection.close()
            raise

    def _check_thread(self) -> None:
        if threading.get_ident() != self._owner_thread:
            raise RuntimeError("history repository must be used from its owning thread")

    def _now(self) -> datetime:
        now = self._clock()
        if now.tzinfo is None:
            raise ValueError("clock must return timezone-aware datetime")
        return now.astimezone(UTC)

    def _image_path(self, relative_path: str) -> Path:
        parts = relative_path.split("/")
        if (
            len(parts) != 2
            or parts[0] != "screenshots"
            or not re.fullmatch(r"[0-9a-f]{32}\.png", parts[1])
        ):
            raise ValueError("screenshot path is not a managed PNG path")
        candidate = (self._data_dir / Path(*relative_path.split("/"))).resolve()
        root = self._screenshots_dir.resolve()
        if candidate.parent != root or candidate.suffix.lower() != ".png":
            raise ValueError("screenshot path is outside the screenshot directory")
        return candidate

    def _recover_files(self) -> None:
        referenced = {
            row[0] for row in self._connection.execute("SELECT relative_path FROM screenshots")
        }
        for path in self._screenshots_dir.iterdir():
            if path.name.endswith(".tmp"):
                path.unlink(missing_ok=True)
            elif path.name.endswith(".delete"):
                original = path.with_suffix(".png")
                relative_path = f"screenshots/{original.name}"
                if relative_path in referenced and not original.exists():
                    os.replace(path, original)
                else:
                    path.unlink(missing_ok=True)
            elif path.suffix.lower() == ".png" and f"screenshots/{path.name}" not in referenced:
                path.unlink(missing_ok=True)

    def save_screenshot(self, image: QImage, captured_at: datetime | None = None) -> ScreenshotId:
        self._check_thread()
        if image.isNull():
            raise ValueError("cannot save a null screenshot")
        self._prune_expired()
        screenshot_id = ScreenshotId(uuid.uuid4().hex)
        relative_path = f"screenshots/{screenshot_id.value}.png"
        destination = self._image_path(relative_path)
        temporary = destination.with_suffix(".tmp")
        timestamp = captured_at or self._now()
        if timestamp.tzinfo is None:
            raise ValueError("captured_at must be timezone-aware")
        timestamp = timestamp.astimezone(UTC)
        try:
            encoded = image.save(str(temporary), "PNG")
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        if not encoded:
            temporary.unlink(missing_ok=True)
            raise OSError("failed to encode screenshot as PNG")
        installed = False
        try:
            if destination.exists():
                raise FileExistsError("generated screenshot ID already exists")
            os.replace(temporary, destination)
            installed = True
            with self._connection:
                self._connection.execute(
                    "INSERT INTO screenshots VALUES (?, ?, ?, ?, ?)",
                    (
                        screenshot_id.value,
                        timestamp.isoformat(),
                        relative_path,
                        image.width(),
                        image.height(),
                    ),
                )
        except Exception:
            if installed:
                destination.unlink(missing_ok=True)
            temporary.unlink(missing_ok=True)
            raise
        return screenshot_id

    def list_screenshots(self, limit: int = 100) -> tuple[ScreenshotHistoryItem, ...]:
        self._check_thread()
        if limit <= 0:
            return ()
        self._prune_expired()
        rows = self._connection.execute(
            "SELECT id, created_at, relative_path, width, height FROM screenshots "
            "ORDER BY created_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return tuple(
            ScreenshotHistoryItem(
                ScreenshotId(row[0]), datetime.fromisoformat(row[1]), row[2], row[3], row[4]
            )
            for row in rows
        )

    def load_original(self, screenshot_id: ScreenshotId) -> QImage | None:
        self._check_thread()
        row = self._connection.execute(
            "SELECT relative_path FROM screenshots WHERE id = ?", (screenshot_id.value,)
        ).fetchone()
        if row is None:
            return None
        path = self._image_path(row[0])
        image = QImage(str(path))
        return None if image.isNull() else image

    def delete_screenshot(self, screenshot_id: ScreenshotId) -> bool:
        self._check_thread()
        row = self._connection.execute(
            "SELECT relative_path FROM screenshots WHERE id = ?", (screenshot_id.value,)
        ).fetchone()
        if row is None:
            return False
        path = self._image_path(row[0])
        tombstone = path.with_suffix(".delete")
        if path.exists():
            os.replace(path, tombstone)
        try:
            with self._connection:
                self._connection.execute(
                    "DELETE FROM screenshots WHERE id = ?", (screenshot_id.value,)
                )
        except Exception:
            if tombstone.exists():
                os.replace(tombstone, path)
            raise
        try:
            tombstone.unlink(missing_ok=True)
        except OSError as exc:
            logger.exception("could not remove deleted screenshot file %s", tombstone)
            raise OSError("screenshot metadata was deleted but image cleanup failed") from exc
        return True

    def _prune_expired(self) -> None:
        expiry = (self._now() - RETENTION).isoformat()
        rows = self._connection.execute(
            "SELECT id FROM screenshots WHERE created_at < ?", (expiry,)
        ).fetchall()
        for (record_id,) in rows:
            self.delete_screenshot(ScreenshotId(record_id))

    def close(self) -> None:
        self._check_thread()
        self._connection.close()
