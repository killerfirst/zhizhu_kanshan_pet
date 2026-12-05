"""Turn a briefly held screenshot into a local pixel-food drag."""

from PySide6.QtCore import QElapsedTimer, QEvent, QMimeData, Qt, QTimer, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QLabel

from .food_drag_visual import FoodDragSparkles, food_pixmap

FEED_MIME = "application/x-kanshan-screenshot-id"
HOLD_MS = 120


class FeedingThumbnail(QLabel):
    drag_started = Signal()
    drag_finished = Signal(bool)

    def __init__(self, screenshot_id, parent) -> None:
        super().__init__("缩略图加载中", parent)
        self.screenshot_id = screenshot_id
        self._held = QElapsedTimer()
        self._origin = None
        self._moved = False
        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._hold_timer.timeout.connect(self._hold_elapsed)
        self.setToolTip("短按住缩略图，再拖动像素饼干喂给看山")

    def mousePressEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.screenshot_id is not None
            and not self.pixmap().isNull()
        ):
            self._origin = event.position().toPoint()
            self._moved = False
            self._held.start()
            self._hold_timer.start(HOLD_MS)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._reset_hold()
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._origin is None:
            return
        if not event.buttons() & Qt.MouseButton.LeftButton:
            self._reset_hold()
            return
        distance = (event.position().toPoint() - self._origin).manhattanLength()
        if distance < QApplication.startDragDistance():
            self._moved = False
            return
        self._moved = True
        if self._held.elapsed() >= HOLD_MS:
            self._begin_drag()

    def _hold_elapsed(self) -> None:
        if self._origin is not None and self._moved:
            self._begin_drag()

    def _reset_hold(self) -> None:
        self._origin = None
        self._moved = False
        self._hold_timer.stop()

    def event(self, event) -> bool:
        if event.type() in (QEvent.Type.UngrabMouse, QEvent.Type.WindowDeactivate):
            if self._origin is not None:
                self._reset_hold()
        return super().event(event)

    def hideEvent(self, event) -> None:
        self._reset_hold()
        super().hideEvent(event)

    def _begin_drag(self) -> None:
        self._reset_hold()
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(FEED_MIME, self.screenshot_id.value.encode("utf-8"))
        drag.setMimeData(mime)
        pixmap = food_pixmap()
        pixmap.setDevicePixelRatio(1)
        drag.setPixmap(pixmap)
        drag.setHotSpot(pixmap.rect().center())
        self.drag_started.emit()
        sparkles = FoodDragSparkles()
        result = Qt.DropAction.IgnoreAction
        try:
            sparkles.start()
            result = drag.exec(Qt.DropAction.CopyAction)
        finally:
            sparkles.stop()
            self.drag_finished.emit(result == Qt.DropAction.CopyAction)
            drag.deleteLater()


class AnswerCookie(FeedingThumbnail):
    """A cookie bound to the exact conversation visible when the drag starts."""

    def __init__(self, parent) -> None:
        super().__init__(None, parent)
        self.setPixmap(food_pixmap().scaled(32, 32))
        self.setFixedSize(32, 32)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setAccessibleName("按住饼干拖给看山，整理当前问答为知识笔记")
        self.setToolTip("按住饼干拖给看山；松手即发送当前问答文字整理笔记")
        self.turns = ()
        self.drag_snapshot = None
        self.setEnabled(False)

    def set_source(self, screenshot_id, turns=()) -> None:
        self._reset_hold()
        self.screenshot_id = screenshot_id
        self.turns = tuple(turns)
        self.setEnabled(bool(screenshot_id and turns))

    def _begin_drag(self) -> None:
        if self.screenshot_id is None or not self.turns:
            return
        self.drag_snapshot = (self.screenshot_id, self.turns)
        try:
            super()._begin_drag()
        finally:
            self.drag_snapshot = None
