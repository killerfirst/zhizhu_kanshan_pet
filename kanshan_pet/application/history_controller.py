"""Asynchronous GUI-facing access to the local screenshot history repository."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QImage

from kanshan_pet.application.ports import HistoryRepository
from kanshan_pet.domain.history import QuestionTurn, ScreenshotId


class _HistoryWorker(QObject):
    ready = Signal()
    saved = Signal(object)
    listed = Signal(object)
    searched = Signal(str, object)
    completed = Signal(str, str, object)
    operation_failed = Signal(str, str)
    thumbnail_ready = Signal(object, object)
    loaded = Signal(object, object)
    deleted = Signal(object, bool)
    failed = Signal(str, str)
    closed = Signal()

    def __init__(
        self, repository_factory: Callable[[Path], HistoryRepository], data_dir: Path
    ) -> None:
        super().__init__()
        self._repository_factory = repository_factory
        self._data_dir = data_dir
        self._repository: HistoryRepository | None = None
        self._pending_thumbnails: deque[ScreenshotId] = deque()
        self._thumbnail_timer = QTimer(self)
        self._thumbnail_timer.setSingleShot(True)
        self._thumbnail_timer.timeout.connect(self._make_thumbnail)

    @Slot()
    def initialize(self) -> None:
        try:
            self._repository = self._repository_factory(self._data_dir)
            self.ready.emit()
        except Exception as exc:
            self.failed.emit("initialize", str(exc))

    @Slot(object)
    def save(self, request: object) -> None:
        try:
            self._require_repository()
            image, captured_at, screenshot_id = request
            self.saved.emit(self._repository.save_screenshot(image, captured_at, screenshot_id))
        except Exception as exc:
            self.failed.emit("save", str(exc))

    @Slot(int, str, str)
    def list(self, limit: int, query: str, request_id: str) -> None:
        self._thumbnail_timer.stop()
        self._pending_thumbnails.clear()
        try:
            self._require_repository()
            items = self._repository.list_screenshots(limit, query)
            if request_id:
                self.searched.emit(request_id, items)
            else:
                self.listed.emit(items)
            self._pending_thumbnails.extend(item.id for item in items)
            if self._pending_thumbnails:
                self._thumbnail_timer.start(0)
        except Exception as exc:
            if request_id:
                self.operation_failed.emit("search", request_id)
            else:
                self.failed.emit("list", str(exc))

    @Slot(str, str, object)
    def run_operation(self, name: str, request_id: str, operation: object) -> None:
        if name == "delete_all_screenshots":
            self._thumbnail_timer.stop()
            self._pending_thumbnails.clear()
        try:
            self._require_repository()
            result = operation(self._repository)
        except Exception:
            self.operation_failed.emit(name, request_id)
        else:
            self.completed.emit(name, request_id, result)

    @Slot()
    def _make_thumbnail(self) -> None:
        if not self._pending_thumbnails:
            return
        screenshot_id = self._pending_thumbnails.popleft()
        thumbnail = None
        try:
            image = self._repository.load_original(screenshot_id)
            if image is not None and not image.isNull():
                thumbnail = image.scaled(
                    image.size().boundedTo(QSize(160, 96)),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
        except Exception:
            # The row can still offer deletion when its original cannot be read.
            pass
        self.thumbnail_ready.emit(screenshot_id, thumbnail)
        if self._pending_thumbnails:
            self._thumbnail_timer.start(0)

    @Slot(str)
    def load(self, value: str) -> None:
        try:
            self._require_repository()
            self.loaded.emit(
                ScreenshotId(value), self._repository.load_original(ScreenshotId(value))
            )
        except Exception as exc:
            self.failed.emit("load", str(exc))

    @Slot(str)
    def delete(self, value: str) -> None:
        try:
            self._require_repository()
            screenshot_id = ScreenshotId(value)
            deleted = self._repository.delete_screenshot(screenshot_id)
            if screenshot_id in self._pending_thumbnails:
                self._pending_thumbnails.remove(screenshot_id)
            self.deleted.emit(screenshot_id, deleted)
        except Exception as exc:
            self.failed.emit("delete", str(exc))

    @Slot()
    def shutdown(self) -> None:
        self._thumbnail_timer.stop()
        self._pending_thumbnails.clear()
        try:
            if self._repository is not None:
                repository, self._repository = self._repository, None
                repository.close()
        except Exception as exc:
            self.failed.emit("close", str(exc))
        finally:
            self.closed.emit()

    def _require_repository(self) -> None:
        if self._repository is None:
            raise RuntimeError("screenshot history is not ready")


class HistoryController(QObject):
    """Own one worker thread for all screenshot database and file operations."""

    ready = Signal()
    screenshot_saved = Signal(object)
    screenshots_listed = Signal(object)
    screenshots_searched = Signal(str, object)
    completed = Signal(str, str, object)
    operation_failed = Signal(str, str)
    thumbnail_ready = Signal(object, object)
    original_loaded = Signal(object, object)
    screenshot_deleted = Signal(object, bool)
    failed = Signal(str, str)
    shutdown_complete = Signal()
    notes_invalidated = Signal()

    _save_requested = Signal(object)
    _list_requested = Signal(int, str, str)
    _operation_requested = Signal(str, str, object)
    _load_requested = Signal(str)
    _delete_requested = Signal(str)
    _shutdown_requested = Signal()

    def __init__(
        self,
        data_dir: Path,
        repository_factory: Callable[[Path], HistoryRepository],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._thread = QThread(self)
        self._worker = _HistoryWorker(repository_factory, data_dir)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.initialize)
        self._save_requested.connect(self._worker.save)
        self._list_requested.connect(self._worker.list)
        self._operation_requested.connect(self._worker.run_operation)
        self._load_requested.connect(self._worker.load)
        self._delete_requested.connect(self._worker.delete)
        self._shutdown_requested.connect(self._worker.shutdown)
        self._worker.ready.connect(self.ready)
        self._worker.saved.connect(self.screenshot_saved)
        self._worker.listed.connect(self.screenshots_listed)
        self._worker.searched.connect(self.screenshots_searched)
        self._worker.completed.connect(self.completed)
        self._worker.operation_failed.connect(self.operation_failed)
        self._worker.thumbnail_ready.connect(self.thumbnail_ready)
        self._worker.loaded.connect(self.original_loaded)
        self._worker.deleted.connect(self.screenshot_deleted)
        self._worker.failed.connect(self.failed)
        self._worker.closed.connect(self._thread.quit)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self.shutdown_complete)
        self._thread.start()
        self._closing = False

    def save_screenshot(
        self,
        image: QImage,
        captured_at: datetime | None = None,
        screenshot_id: ScreenshotId | None = None,
    ) -> None:
        if not self._closing:
            self._save_requested.emit((image.copy(), captured_at, screenshot_id))

    def list_screenshots(self, limit: int = 100) -> None:
        if not self._closing:
            self._list_requested.emit(limit, "", "")

    def search_screenshots(self, query: str, request_id: str, limit: int = 100) -> None:
        if not self._closing:
            self._list_requested.emit(limit, query, request_id)

    def save_turn(self, screenshot_id: ScreenshotId, turn: QuestionTurn) -> None:
        self._run(
            "save_turn", screenshot_id.value, lambda repo: repo.save_turn(screenshot_id, turn)
        )

    def load_turns(
        self, screenshot_id: ScreenshotId, request_id: str, *, for_feeding: bool = False
    ) -> None:
        self._run(
            "feed_turns" if for_feeding else "load_turns",
            request_id,
            lambda repo: repo.load_turns(screenshot_id),
        )

    def check_note(self, request_id: str, source_digest: str) -> None:
        self._run("check_note", request_id, lambda repo: repo.has_note(source_digest))

    def save_note(self, note_id: str, text: str, source_digest: str) -> None:
        self._run("save_note", note_id, lambda repo: repo.save_note(note_id, text, source_digest))

    def list_notes(self, request_id: str) -> None:
        self._run("list_notes", request_id, lambda repo: repo.list_notes())

    def search_notes(self, query: str, request_id: str) -> None:
        self._run("search_notes", request_id, lambda repo: repo.search_notes(query))

    def delete_note(self, note_id: str) -> None:
        self._run("delete_note", note_id, lambda repo: repo.delete_note(note_id))
        self.notes_invalidated.emit()

    def _run(
        self, name: str, request_id: str, operation: Callable[[HistoryRepository], object]
    ) -> None:
        if not self._closing:
            self._operation_requested.emit(name, request_id, operation)

    def load_original(self, screenshot_id: ScreenshotId) -> None:
        if not self._closing:
            self._load_requested.emit(screenshot_id.value)

    def delete_screenshot(self, screenshot_id: ScreenshotId) -> None:
        if not self._closing:
            self._delete_requested.emit(screenshot_id.value)

    def delete_all_screenshots(self, request_id: str) -> None:
        self._run("delete_all_screenshots", request_id, lambda repo: repo.delete_all_screenshots())

    def shutdown(self) -> None:
        if not self._closing:
            self._closing = True
            self._shutdown_requested.emit()
