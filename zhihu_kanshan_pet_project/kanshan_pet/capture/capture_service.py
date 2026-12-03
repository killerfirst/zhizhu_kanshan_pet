"""Own the active region-selection overlay and return one explicit outcome."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from kanshan_pet.application.ports import (
    CaptureCancelled,
    CaptureCompleted,
    CaptureFailure,
    ImageFrame,
)
from kanshan_pet.ui.capture_overlay import CaptureOverlay


class CaptureHandle(QObject):
    completed = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._overlay: CaptureOverlay | None = None
        self._finished = False

    def cancel(self) -> bool:
        if self._finished:
            return False
        if self._overlay is None:
            self._complete(CaptureCancelled())
        else:
            self._overlay.cancel()
        return True

    def _complete(self, outcome: object) -> None:
        if self._finished:
            return
        self._finished = True
        self.completed.emit(outcome)


class CaptureService(QObject):
    """Create and close capture overlays; no OCR or persistence is performed here."""

    def __init__(
        self,
        *,
        screen_provider: Callable | None = None,
        overlay_factory: Callable = CaptureOverlay,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._screen_provider = screen_provider or QGuiApplication.primaryScreen
        self._overlay_factory = overlay_factory
        self._active: CaptureHandle | None = None
        self._closed = False

    def capture(self) -> CaptureHandle:
        handle = CaptureHandle(self)
        if self._closed:
            QTimer.singleShot(
                0, self, lambda: self._complete(handle, CaptureFailure("截图服务已关闭"))
            )
            return handle
        if self._active is not None:
            previous = self._active
            self._active = None
            previous.cancel()
        self._active = handle
        try:
            screen = self._screen_provider()
            if screen is None:
                raise RuntimeError("没有可用的屏幕")
            overlay = self._overlay_factory(screen)
        except (RuntimeError, TypeError, ValueError) as exc:
            outcome = CaptureFailure(str(exc))
            QTimer.singleShot(0, self, lambda: self._complete(handle, outcome))
            return handle

        handle._overlay = overlay
        overlay.captured.connect(lambda image: self._captured(handle, screen, image))
        overlay.cancelled.connect(lambda: self._complete(handle, CaptureCancelled()))
        overlay.failed.connect(lambda message: self._complete(handle, CaptureFailure(message)))
        QTimer.singleShot(0, overlay, overlay.begin)
        return handle

    def shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._active is not None:
            handle = self._active
            self._active = None
            handle.cancel()

    def _captured(self, handle: CaptureHandle, screen, image) -> None:
        try:
            frame = ImageFrame(image=image, screen_geometry=screen.geometry())
        except (RuntimeError, TypeError, ValueError) as exc:
            self._complete(handle, CaptureFailure(str(exc)))
            return
        self._complete(handle, CaptureCompleted(frame))

    def _complete(self, handle: CaptureHandle, outcome: object) -> None:
        overlay = handle._overlay
        if overlay is not None:
            overlay.hide()
            overlay.deleteLater()
            handle._overlay = None
        if self._active is handle:
            self._active = None
        # Completed handles are owned by their callers, not retained for the
        # duration of the desktop session by the service's QObject children.
        handle.setParent(None)
        handle._complete(outcome)
