"""Local, left/right conversation bubbles with original character avatars."""

from PySide6.QtCore import QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from .desktop_theme import BORDER, INK, MUTED, WHITE


def chat_avatar(catalog=None, *, mine: bool = False) -> QPixmap:
    """Render a stable portrait from the active outfit's existing idle frame."""
    size = 42
    avatar = QPixmap(size * 2, size * 2)
    avatar.setDevicePixelRatio(2)
    avatar.fill(Qt.GlobalColor.transparent)
    painter = QPainter(avatar)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    background = QColor("#f6e5c0" if mine else "#f8e6bd")
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, size, size), 11, 11)
    painter.setClipPath(clip)
    painter.fillPath(clip, background)
    if not mine and catalog is not None:
        spec = catalog.animations["idle"]
        image = QImageReader(str(spec.path)).read()
        crop = QRect(spec.source_box)
        crop.setHeight(max(1, round(crop.height() * 0.65)))
        if not image.isNull():
            portrait = image.copy(crop)
            if not portrait.isNull():
                scaled = portrait.scaled(
                    (size - 6) * 2,
                    (size - 6) * 2,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                width, height = scaled.width() / 2, scaled.height() / 2
                painter.drawImage(
                    QRectF((size - width) / 2, (size - height) / 2, width, height), scaled
                )
                painter.end()
                return avatar
    # A neutral profile silhouette if no local portrait is available.
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#735d3b" if mine else "#9b815b"))
    painter.drawEllipse(QRectF(15, 8, 12, 12))
    painter.drawRoundedRect(QRectF(9, 22, 24, 18), 8, 8)
    painter.end()
    return avatar


class ChatMessage(QWidget):
    def __init__(self, text: str, *, mine: bool, avatar: QPixmap, parent) -> None:
        super().__init__(parent)
        self.mine = mine
        self.text = text
        self.role = "我" if mine else "看山"
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(9)
        self.avatar = QLabel(self)
        self.avatar.setFixedSize(42, 42)
        self.avatar.setPixmap(avatar)
        self.avatar.setAccessibleName(f"{self.role}的头像")
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.content = QWidget(self)
        messages = QVBoxLayout(self.content)
        messages.setContentsMargins(0, 0, 0, 0)
        messages.setSpacing(4)
        name = QLabel(self.role, self.content)
        name.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        self.bubble = QLabel(text, self.content)
        self.bubble.setTextFormat(Qt.TextFormat.PlainText)
        self.bubble.setWordWrap(True)
        self.bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bubble.setStyleSheet(
            f"QLabel {{ color: {INK}; background: {'#ffedbf' if mine else WHITE}; "
            f"border: 1px solid {'#9c6d33' if mine else BORDER}; "
            "border-radius: 5px; padding: 10px 12px; }"
        )
        side = Qt.AlignmentFlag.AlignRight if mine else Qt.AlignmentFlag.AlignLeft
        messages.addWidget(name, alignment=side)
        messages.addWidget(self.bubble, alignment=side)
        top = Qt.AlignmentFlag.AlignTop
        if mine:
            row.addStretch(1)
            row.addWidget(self.content, alignment=top)
            row.addWidget(self.avatar, alignment=top)
        else:
            row.addWidget(self.avatar, alignment=top)
            row.addWidget(self.content, alignment=top)
            row.addStretch(1)

    def fit_width(self, viewport_width: int) -> None:
        cap = max(90, min(int(viewport_width * 0.72), viewport_width - 74))
        self.bubble.ensurePolished()
        metrics = self.bubble.fontMetrics()
        natural = max(
            (metrics.horizontalAdvance(line) for line in self.text.splitlines()), default=0
        )
        width = min(cap, max(56, natural + 36))
        self.bubble.setFixedWidth(width)
        self.bubble.setFixedHeight(self.bubble.heightForWidth(width))
        self.content.setFixedWidth(width)


class ChatTranscript(QScrollArea):
    def __init__(self, parent, pet_avatar: QPixmap) -> None:
        super().__init__(parent)
        self.setAccessibleName("本次截图的完整对话记录")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setStyleSheet(
            f"QScrollArea {{background: #fcf6eb; border: 1px solid {BORDER}; border-radius: 5px;}}"
        )
        self._canvas = QWidget()
        self._canvas.setStyleSheet("QWidget { background: transparent; }")
        self._layout = QVBoxLayout(self._canvas)
        self._layout.setContentsMargins(12, 14, 12, 14)
        self._layout.setSpacing(16)
        self._layout.addStretch(1)
        self.setWidget(self._canvas)
        self._avatars = {False: pet_avatar, True: chat_avatar(mine=True)}
        self.messages: list[ChatMessage] = []
        self._follow_end = True
        self.verticalScrollBar().rangeChanged.connect(self._range_changed)
        self.verticalScrollBar().sliderPressed.connect(self._stop_following)
        self.verticalScrollBar().actionTriggered.connect(self._stop_following)
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setSingleShot(True)
        self._scroll_timer.timeout.connect(self._scroll_to_end)

    def append_message(self, text: str, *, mine: bool) -> None:
        message = ChatMessage(text, mine=mine, avatar=self._avatars[mine], parent=self._canvas)
        message.fit_width(max(200, self.viewport().width() - 24))
        self.messages.append(message)
        self._layout.insertWidget(self._layout.count() - 1, message)
        self._follow_end = True
        self._scroll_timer.start(0)

    def remove_pending(self) -> None:
        for _ in range(2):
            message = self.messages.pop()
            self._layout.removeWidget(message)
            message.hide()
            message.deleteLater()

    def toPlainText(self) -> str:
        return "\n\n".join(f"{item.role}\n{item.text}" for item in self.messages)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        for message in getattr(self, "messages", ()):
            message.fit_width(max(200, self.viewport().width() - 24))

    def _scroll_to_end(self) -> None:
        if not self._follow_end:
            return
        self._layout.activate()
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _range_changed(self, _minimum: int, maximum: int) -> None:
        if self._follow_end:
            self.verticalScrollBar().setValue(maximum)

    def _stop_following(self, *_args) -> None:
        self._follow_end = False

    def wheelEvent(self, event) -> None:
        self._stop_following()
        super().wheelEvent(event)
