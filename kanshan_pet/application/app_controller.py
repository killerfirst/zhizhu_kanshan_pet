"""Application composition root for screenshot and local OCR resources."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from kanshan_pet.application.question_controller import QuestionController
from kanshan_pet.capture.capture_service import CaptureService
from kanshan_pet.ocr.service import OCRService


class AppController(QObject):
    review_ready = Signal(str, object)
    no_text_detected = Signal(str)
    failed = Signal(str, object)
    shutdown_complete = Signal()

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        capture_service: CaptureService | None = None,
        ocr_service: OCRService | None = None,
    ) -> None:
        super().__init__(parent)
        self.capture_service = capture_service or CaptureService(parent=self)
        self.ocr_service = ocr_service or OCRService(parent=self)
        self.question_controller = QuestionController(
            self.capture_service, self.ocr_service, parent=self
        )
        self.question_controller.review_ready.connect(self.review_ready)
        self.question_controller.no_text_detected.connect(self.no_text_detected)
        self.question_controller.failed.connect(self.failed)
        self.ocr_service.stopped.connect(self._complete_shutdown)
        self._started = False
        self._closed = False
        self._shutdown_finished = False

    def start(self) -> None:
        if self._started or self._closed:
            return
        self._started = True
        self.ocr_service.start()

    def begin_capture(self):
        if self._closed:
            raise RuntimeError("application controller is closed")
        self.start()
        return self.question_controller.begin_capture()

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.question_controller.shutdown()
        self.capture_service.shutdown()
        self.ocr_service.shutdown()

    def _complete_shutdown(self) -> None:
        if self._closed and not self._shutdown_finished:
            self._shutdown_finished = True
            self.shutdown_complete.emit()
