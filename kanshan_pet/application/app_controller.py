"""Application composition root for screenshot and local OCR resources."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from PySide6.QtCore import QObject, QStandardPaths, Signal

from kanshan_pet.application.feeding_controller import FeedingController
from kanshan_pet.application.history_controller import HistoryController
from kanshan_pet.application.question_controller import QuestionController
from kanshan_pet.capture.capture_service import CaptureService
from kanshan_pet.domain.history import QuestionTurn, ScreenshotId
from kanshan_pet.domain.question import QuestionContext
from kanshan_pet.domain.task import TaskId
from kanshan_pet.infrastructure.history.sqlite_history_repository import (
    SqliteHistoryRepository,
)
from kanshan_pet.infrastructure.knowledge_client import KnowledgeClient
from kanshan_pet.ocr.service import OCRService


class AppController(QObject):
    review_ready = Signal(str, object)
    no_text_detected = Signal(str)
    failed = Signal(str, object)
    answer_ready = Signal(str, object)
    state_changed = Signal(str, object)
    long_wait_prompt = Signal(str)
    long_wait_resolved = Signal(str)
    shutdown_complete = Signal()

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        capture_service: CaptureService | None = None,
        ocr_service: OCRService | None = None,
        history_controller: HistoryController | None = None,
        knowledge_client: KnowledgeClient | None = None,
        history_data_dir: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.capture_service = capture_service or CaptureService(parent=self)
        self.ocr_service = ocr_service or OCRService(parent=self)
        if history_controller is None:
            location = history_data_dir or Path(
                QStandardPaths.writableLocation(
                    QStandardPaths.StandardLocation.AppLocalDataLocation
                )
            )
            history_controller = HistoryController(location, SqliteHistoryRepository, parent=self)
        self.history_controller = history_controller
        self.knowledge_client = knowledge_client or KnowledgeClient(parent=self)
        self.feeding_controller = FeedingController(
            self.history_controller, self.knowledge_client, self
        )
        self.question_controller = QuestionController(
            self.capture_service,
            self.ocr_service,
            parent=self,
            knowledge_client=self.knowledge_client,
        )
        self.question_controller.review_ready.connect(self.review_ready)
        self.question_controller.no_text_detected.connect(self.no_text_detected)
        self.question_controller.failed.connect(self.failed)
        self.question_controller.capture_completed.connect(self._archive_capture)
        self.question_controller.turn_completed.connect(self._archive_turn)
        self.question_controller.answer_ready.connect(self.answer_ready)
        self.question_controller.state_changed.connect(self.state_changed)
        self.question_controller.long_wait_prompt.connect(self.long_wait_prompt)
        self.question_controller.long_wait_resolved.connect(self.long_wait_resolved)
        self.ocr_service.stopped.connect(self._complete_shutdown)
        self.history_controller.shutdown_complete.connect(self._complete_shutdown)
        self.knowledge_client.closed.connect(self._complete_shutdown)
        self._started = False
        self._closed = False
        self._shutdown_finished = False
        self._ocr_shutdown_finished = False
        self._history_shutdown_finished = False
        self._knowledge_shutdown_finished = False

    def _archive_capture(self, task_id: str, frame) -> None:
        if not self._closed:
            self.history_controller.save_screenshot(
                frame.image, datetime.now(UTC), ScreenshotId(UUID(task_id).hex)
            )

    def _archive_turn(self, task_id: str, turn: QuestionTurn) -> None:
        if not self._closed:
            self.history_controller.save_turn(ScreenshotId(UUID(task_id).hex), turn)

    def start(self) -> None:
        if self._started or self._closed:
            return
        self._started = True
        self.ocr_service.start()
        self.knowledge_client.start()

    def begin_capture(self):
        if self._closed:
            raise RuntimeError("application controller is closed")
        self.start()
        return self.question_controller.begin_capture()

    def confirm_question(self, context: QuestionContext) -> bool:
        if self._closed:
            return False
        return self.question_controller.confirm_and_ask(context.source_task_id, context)

    def cancel_question(self, task_id: TaskId) -> bool:
        return self.question_controller.cancel(task_id)

    def continue_wait(self, task_id: TaskId) -> bool:
        return self.question_controller.continue_wait(task_id)

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.feeding_controller.shutdown()
        self.question_controller.shutdown()
        self.capture_service.shutdown()
        self.ocr_service.shutdown()
        self.history_controller.shutdown()
        self.knowledge_client.close()

    def _complete_shutdown(self) -> None:
        if self.sender() is self.ocr_service:
            self._ocr_shutdown_finished = True
        elif self.sender() is self.history_controller:
            self._history_shutdown_finished = True
        elif self.sender() is self.knowledge_client:
            self._knowledge_shutdown_finished = True
        if (
            self._closed
            and not self._shutdown_finished
            and self._ocr_shutdown_finished
            and self._history_shutdown_finished
            and self._knowledge_shutdown_finished
        ):
            self._shutdown_finished = True
            self.shutdown_complete.emit()
