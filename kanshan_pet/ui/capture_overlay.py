"""Single-screen region selection overlay for explicit user initiated captures."""

from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QPixmap, QPolygon
from PySide6.QtWidgets import QWidget

from .desktop_theme import EDGE, GOLD, INK, WHITE, pixel_outline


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
        painter.fillRect(self.rect(), QColor(22, 26, 38, 115))
        if self._start is not None and self._end is not None:
            selection = QRect(self._start, self._end).normalized().intersected(self.rect())
            painter.save()
            painter.setClipRect(selection)
            painter.drawImage(self.rect(), self._frame)
            painter.restore()
            self._draw_selection(painter, selection)
            x0, y0, x1, y1 = self._pixel_bounds()
            size = f"{x1 - x0} × {y1 - y0}"
            above = selection.top() >= 37
            below = selection.bottom() <= self.height() - 38
            if above and below:
                self._draw_badge(
                    painter, size, selection.left() + 12, selection.top() - 33, fill=GOLD
                )
                self._draw_badge(
                    painter, "Esc 取消", selection.right() - 88, selection.bottom() + 5
                )
            else:
                badge_y = selection.top() - 33 if above else selection.bottom() + 5 if below else 8
                self._draw_badge(
                    painter, f"{size}   ·   Esc 取消", selection.left() + 12, badge_y, fill=GOLD
                )
        else:
            text = "拖动选择截图区域   ·   Esc 取消"
            self._draw_badge(painter, text, self.width() // 2, 22, centered=True)
        painter.end()

    @staticmethod
    def _draw_selection(painter: QPainter, selection: QRect) -> None:
        if selection.width() < 4 or selection.height() < 4:
            return
        outline = selection.adjusted(1, 1, -1, -1)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(EDGE), 4))
        painter.drawRect(outline)
        painter.setPen(QPen(QColor(GOLD), 2))
        painter.drawRect(outline)
        if min(selection.width(), selection.height()) < 28:
            return
        painter.setPen(QPen(QColor(EDGE), 2))
        painter.setBrush(QColor(GOLD))
        corner = ((-3, -3), (10, -3), (10, 2), (2, 2), (2, 10), (-3, 10))
        for origin, dx, dy in (
            (outline.topLeft(), 1, 1),
            (outline.topRight(), -1, 1),
            (outline.bottomLeft(), 1, -1),
            (outline.bottomRight(), -1, -1),
        ):
            painter.drawPolygon(QPolygon([origin + QPoint(dx * x, dy * y) for x, y in corner]))

    def _draw_badge(
        self, painter: QPainter, text: str, x: int, y: int, *, fill: str = WHITE, centered=False
    ) -> None:
        if self.width() < 250 or self.height() < 80:
            return
        font = painter.font()
        font.setPixelSize(15)
        font.setBold(True)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(text) + 20
        left = x - width // 2 if centered else x
        box = QRect(
            max(6, min(left, self.width() - width - 6)),
            max(6, min(y, self.height() - 36)),
            width,
            29,
        )
        painter.setPen(QPen(QColor(EDGE), 2))
        painter.setBrush(QColor(fill))
        painter.drawPolygon(pixel_outline(box))
        painter.setPen(QColor(INK))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def closeEvent(self, event) -> None:
        if not self._finished:
            self._finished = True
            self.cancelled.emit()
        super().closeEvent(event)

    def _pixel_bounds(self) -> tuple[int, int, int, int]:
        assert self._start is not None and self._end is not None
        left = min(self._start.x(), self._end.x())
        top = min(self._start.y(), self._end.y())
        right = max(self._start.x(), self._end.x()) + 1
        bottom = max(self._start.y(), self._end.y()) + 1
        x0 = max(0, math.floor(left * self._dpr))
        y0 = max(0, math.floor(top * self._dpr))
        x1 = min(self._frame.width(), math.ceil(right * self._dpr))
        y1 = min(self._frame.height(), math.ceil(bottom * self._dpr))
        return x0, y0, x1, y1

    def _capture_selection(self) -> None:
        x0, y0, x1, y1 = self._pixel_bounds()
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
