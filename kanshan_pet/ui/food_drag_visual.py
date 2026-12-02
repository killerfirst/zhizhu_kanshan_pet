"""Original pixel-art cookie and animated, input-transparent drag sparkles."""

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

# 16 x 16 hand-authored pixel grid. No user screenshot pixels are used.
_COOKIE = (
    "................",
    ".....oooooo.....",
    "...ooyyyyyyoo...",
    "..oyyhhhyyyyyo..",
    ".oyyhyyyyydyyyo.",
    ".oyyyddyyyyyyyo.",
    ".oyyyddyyyycyyo.",
    "oyyyyyyycyyyyybo",
    "oyyyyyyyyyydyybo",
    "oyycyyddyyyyyybo",
    ".oyyyyyydyyyybo.",
    ".oyyycyyyyyyboo.",
    "..oyyyyyyybboo..",
    "...oobbbboo.....",
    ".....oooo.......",
    "................",
)
_COLORS = {
    "o": "#794524",
    "y": "#edb768",
    "h": "#ffe4a0",
    "b": "#c88646",
    "c": "#ac6835",
    "d": "#75422f",
}


def food_pixmap() -> QPixmap:
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setPen(Qt.PenStyle.NoPen)
    for y, row in enumerate(_COOKIE):
        for x, pixel in enumerate(row):
            if pixel in _COLORS:
                painter.fillRect(x * 3, y * 3, 3, 3, QColor(_COLORS[pixel]))
    painter.end()
    return pixmap


class FoodDragSparkles(QWidget):
    """Animate small pixel stars around the native drag image, without taking input.

    The cookie itself remains a native QDrag pixmap, so it follows the pointer even
    when the platform's drag loop temporarily delays the Qt animation timer.
    """

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.ToolTip
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFixedSize(76, 76)
        self._frame = 0
        self._timer = QTimer(self)
        self._timer.setInterval(80)
        self._timer.timeout.connect(self._advance)

    def start(self) -> None:
        self._advance()
        self.show()
        self._timer.start()

    def _advance(self) -> None:
        self._frame = (self._frame + 1) % 12
        self.move(QCursor.pos() - QPoint(self.width() // 2, self.height() // 2))
        self.update()

    def stop(self) -> None:
        self._timer.stop()
        self.hide()
        self.deleteLater()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        phase = self._frame
        for x, y, offset in ((9, 17, 0), (63, 12, 4), (64, 55, 8)):
            age = (phase + offset) % 12
            if age >= 8:
                continue
            color = QColor("#f6c252" if age < 4 else "#e89f48")
            y -= age // 2
            painter.fillRect(x, y, 3, 3, QColor("#fff0ad"))
            if age in (1, 2, 3, 4):
                painter.fillRect(x - 3, y, 3, 3, color)
                painter.fillRect(x + 3, y, 3, 3, color)
                painter.fillRect(x, y - 3, 3, 3, color)
                painter.fillRect(x, y + 3, 3, 3, color)
        painter.end()
