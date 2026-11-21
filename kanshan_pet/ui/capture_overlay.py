"""Single-screen region selection overlay for explicit user initiated captures."""

from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget


class CaptureOverlay(QWidget):
    """Show a frozen screen image and emit a copied crop or a cancellation."""

    captured = Signal(QImage)
    cancelled = Signal()
    failed = Signal(str)

    def __init__(self, screen) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self._screen = screen
        self._frame = QImage()
        self._dpr = 1.0
        self._start: QPoint | None = None
        self._end: QPoint | None = None
        self._finished = False
        self.setGeometry(screen.geometry())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def begin(self) -> None:
        if self._finished:
            return
        try:
            grabbed = self._screen.grabWindow(0)
            if isinstance(grabbed, QPixmap):
                frame = grabbed.toImage()
            elif isinstance(grabbed, QImage):
                frame = grabbed
            else:
                frame = QImage()
            self._frame = frame.copy()
            self._dpr = float(self._screen.devicePixelRatio())
        except (RuntimeError, TypeError, ValueError) as exc:
            self._finish_failed(f"无法获取屏幕图像：{exc}")
            return
        if self._frame.isNull() or self._dpr <= 0:
            self._finish_failed("无法获取有效的屏幕图像")
            return
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)

    def cancel(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.hide()
        self.cancelled.emit()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._finished:
            self._start = event.position().toPoint()
            self._end = self._start
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._start is not None and not self._finished:
            self._end = event.position().toPoint()
            self.update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._start is not None
            and not self._finished
        ):
            self._end = event.position().toPoint()
            self._capture_selection()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and not self._finished:
            self.cancel()
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.drawImage(self.rect(), self._frame)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 55))
        if self._start is not None and self._end is not None:
            painter.setPen(QPen(QColor("#ffffff"), 1))
            painter.drawRect(QRect(self._start, self._end).normalized())
        painter.end()

    def closeEvent(self, event) -> None:
        if not self._finished:
            self._finished = True
            self.cancelled.emit()
        super().closeEvent(event)

    def _capture_selection(self) -> None:
        assert self._start is not None and self._end is not None
        left = min(self._start.x(), self._end.x())
        top = min(self._start.y(), self._end.y())
        right = max(self._start.x(), self._end.x()) + 1
        bottom = max(self._start.y(), self._end.y()) + 1
        x0 = max(0, math.floor(left * self._dpr))
        y0 = max(0, math.floor(top * self._dpr))
        x1 = min(self._frame.width(), math.ceil(right * self._dpr))
        y1 = min(self._frame.height(), math.ceil(bottom * self._dpr))
        if x1 <= x0 or y1 <= y0:
            self._finish_failed("所选区域为空")
            return
        image = self._frame.copy(x0, y0, x1 - x0, y1 - y0)
        if image.isNull():
            self._finish_failed("无法复制所选区域")
            return
        image.setDevicePixelRatio(1.0)
        self._finished = True
        self.hide()
        self.captured.emit(image)

    def _finish_failed(self, message: str) -> None:
        if self._finished:
            return
        self._finished = True
        self.hide()
        self.failed.emit(message)
