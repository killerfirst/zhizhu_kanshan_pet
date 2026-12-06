"""A non-blocking, in-place walkthrough of the actual desktop controls."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPixmap, QRegion, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .desktop_theme import (
    EDGE,
    GOLD,
    MUTED,
    PAPER,
    UI_ASSETS,
    WIDGET_STYLE,
    PixelButton,
    pixel_outline,
)

_STEPS = (
    (
        "01  截图问答",
        "点「开始截图」框选文字，本地识别后确认提问才发送文字。"
        "也可用 Alt + Shift + G（可用时），无需等待回答即可点下一步。",
    ),
    (
        "02  历史与投喂",
        "点击「截图历史」回看问答，按住有回答的缩略图拖给看山，发送问答文字生成笔记。"
        "到「知识书架」打开一本书阅读。",
    ),
    (
        "03  你的桌面伙伴",
        "单击看山触发互动，按住拖动可移动。在「桌宠装扮」换衣服，在「待机设置」调整小动作。",
    ),
)


class _Spotlight(QWidget):
    """Paint only. All mouse/drag/keyboard input reaches the real widgets."""

    def __init__(self, guide: FirstTimeGuide, host: QWidget) -> None:
        super().__init__(host)
        self._guide = guide
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hide()

    def paintEvent(self, event) -> None:
        guide = self._guide
        targets = guide.highlight_rects
        if not targets:
            return
        painter = QPainter(self)
        # On the home lesson, spotlight the screenshot area. In the other
        # lessons only the sidebar is dimmed, leaving the active page usable
        # and readable (including thumbnail drag sources and outfit options).
        dim = QRegion(guide.dim_rect).subtracted(QRegion(guide.geometry()))
        for target in targets:
            dim = dim.subtracted(QRegion(target))
        painter.setClipRegion(dim)
        painter.fillRect(self.rect(), QColor(43, 28, 20, 100))
        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for target in targets:
            painter.setPen(QPen(QColor(EDGE), 5))
            painter.drawPolygon(pixel_outline(target, step=4))
            painter.setPen(QPen(QColor(GOLD), 3))
            painter.drawPolygon(pixel_outline(target, step=4))


class FirstTimeGuide(QWidget):
    """Keep lesson state separate from the visibility of its host window."""

    capture_requested = Signal()
    dismiss_requested = Signal()
    step_changed = Signal(int)
    active_changed = Signal(bool)

    def __init__(
        self,
        parent: QWidget,
        targets: tuple[tuple[QWidget, ...], ...],
        *,
        sidebar: QWidget,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("firstTimeGuide")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self._targets = targets
        self._sidebar = sidebar
        self._step = 0
        self._active = False
        self.setStyleSheet(
            WIDGET_STYLE
            + f"""
            QFrame#guideCard {{
                background: {PAPER}; border: 2px solid {EDGE}; border-radius: 2px;
            }}
            QLabel#guideCaption {{ color: {MUTED}; font-size: 12px; font-weight: 650; }}
            QLabel#guideStepTitle {{ font-size: 17px; font-weight: 700; }}
            QPushButton#guideNext {{ min-width: 72px; font-weight: 700; }}
            QPushButton#guideSkip {{ padding-left: 4px; padding-right: 4px; }}
            """
        )
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 0, 14, 12)
        self.card = QFrame(self)
        self.card.setObjectName("guideCard")
        outer.addWidget(self.card)
        layout = QVBoxLayout(self.card)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(8)
        portrait = QLabel(self.card)
        portrait.setPixmap(
            QPixmap(str(UI_ASSETS / "kanshan-pixel.png")).scaled(
                28, 34, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
            )
        )
        portrait.setAccessibleName("像素看山")
        header.addWidget(portrait)
        heading = QVBoxLayout()
        heading.setSpacing(0)
        self.step_label = QLabel(self.card)
        self.step_label.setObjectName("guideCaption")
        heading.addWidget(self.step_label)
        self.title = QLabel(self.card)
        self.title.setObjectName("guideStepTitle")
        heading.addWidget(self.title)
        header.addLayout(heading, 1)
        layout.addLayout(header)

        self.message = QLabel(self.card)
        self.message.setWordWrap(True)
        layout.addWidget(self.message)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.dismiss_button = QPushButton("跳过", self.card)
        self.dismiss_button.setObjectName("guideSkip")
        self.dismiss_button.setProperty("role", "link")
        self.dismiss_button.clicked.connect(self.dismiss_requested)
        actions.addWidget(self.dismiss_button)
        actions.addStretch(1)
        self.capture_button = QPushButton("试试截图", self.card)
        self.capture_button.clicked.connect(self.capture_requested)
        actions.addWidget(self.capture_button)
        self.previous_button = QPushButton("上一步", self.card)
        self.previous_button.clicked.connect(self._previous)
        actions.addWidget(self.previous_button)
        self.next_button = PixelButton("下一步", self.card)
        self.next_button.setObjectName("guideNext")
        self.next_button.clicked.connect(self._next)
        actions.addWidget(self.next_button)
        layout.addLayout(actions)

        self._escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._escape.activated.connect(self.dismiss_requested)

        self._spotlight = _Spotlight(self, parent)
        parent.installEventFilter(self)
        sidebar.installEventFilter(self)
        for target in (target for group in targets for target in group):
            target.installEventFilter(self)
        self.hide()

    @property
    def active(self) -> bool:
        return self._active

    @property
    def step(self) -> int:
        return self._step

    def _host_rect(self, widget: QWidget) -> QRect:
        host = self.parentWidget()
        return QRect(widget.mapTo(host, QPoint()), widget.size()).intersected(host.rect())

    @property
    def highlight_rects(self) -> tuple[QRect, ...]:
        targets = []
        for widget in self._targets[self._step]:
            if widget.isVisible() and widget.isEnabled():
                rect = self._host_rect(widget).adjusted(-5, -5, 5, 5)
                if not rect.isEmpty():
                    targets.append(rect.intersected(self.parentWidget().rect()))
        return tuple(targets)

    @property
    def dim_rect(self) -> QRect:
        if self._step == 0 and self._targets[0][0].isVisible():
            return self.parentWidget().rect()
        return self._host_rect(self._sidebar)

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._step = 0
        self.active_changed.emit(True)
        self._show_step()
        self.show()
        self._update_spotlight()
        self.next_button.setFocus()

    def finish(self) -> None:
        was_active = self._active
        self._active = False
        self.hide()
        self._spotlight.hide()
        if was_active:
            self.active_changed.emit(False)

    def _show_step(self) -> None:
        title, message = _STEPS[self._step]
        self.step_label.setText(f"新手教程  ·  {self._step + 1} / {len(_STEPS)}")
        self.title.setText(title)
        self.message.setText(message)
        self.capture_button.setVisible(self._step == 0)
        self.capture_button.setEnabled(self._targets[0][0].isEnabled())
        self.previous_button.setVisible(self._step > 0)
        self.next_button.setText("完成教程" if self._step == len(_STEPS) - 1 else "下一步")
        self._sync_minimum_height()
        self.step_changed.emit(self._step)
        self._update_spotlight()

    def _next(self) -> None:
        if not self._active:
            return
        if self._step == len(_STEPS) - 1:
            self.dismiss_requested.emit()
        else:
            self._step += 1
            self._show_step()

    def _previous(self) -> None:
        if self._active and self._step > 0:
            self._step -= 1
            self._show_step()
            self.next_button.setFocus()

    def _update_spotlight(self) -> None:
        if not self._active or not self.isVisible():
            return
        self._spotlight.setGeometry(self.parentWidget().rect())
        self._spotlight.show()
        self._spotlight.raise_()
        self._spotlight.update()

    def _sync_minimum_height(self) -> None:
        # A word-wrapped card has a larger real height at narrow widths than
        # its minimumSizeHint. Reserve that height so the stacked page above
        # is never squeezed below its own minimum geometry.
        height = self.layout().totalHeightForWidth(self.width())
        if height > 0 and height != self.minimumHeight():
            self.setMinimumHeight(height)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_minimum_height()
        self._update_spotlight()

    def hideEvent(self, event) -> None:
        self._spotlight.hide()
        super().hideEvent(event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_minimum_height()
        self._update_spotlight()

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        self._update_spotlight()

    def eventFilter(self, watched, event) -> bool:
        if event.type() in (
            QEvent.Type.Resize,
            QEvent.Type.Move,
            QEvent.Type.Show,
            QEvent.Type.Hide,
            QEvent.Type.EnabledChange,
        ):
            self._update_spotlight()
        return super().eventFilter(watched, event)
