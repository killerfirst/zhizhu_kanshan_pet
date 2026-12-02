"""Independent desktop control window with an embedded local history page."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPolygonF
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .desktop_theme import WIDGET_STYLE
from .idle_preference_picker import IdlePreferencePicker
from .knowledge_notes_page import KnowledgeNotesPage
from .outfit_picker import OutfitPicker
from .screenshot_history_window import ScreenshotHistoryWindow


class _Portrait(QWidget):
    def __init__(self, player, parent) -> None:
        super().__init__(parent)
        self._player = player
        self.setMinimumHeight(170)
        self.setAccessibleName("当前装扮预览")
        player.frame_ready.connect(self.update)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#e3eee2"))
        painter.drawRoundedRect(QRectF(self.rect()), 14, 14)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.setBrush(QColor("#fffdf1"))
        painter.drawEllipse(QPointF(77, -47), 23, 23)
        for color, points in (
            ("#c8dfce", [(-132, 65), (-54, -39), (33, 65)]),
            ("#acd1bc", [(-32, 65), (51, -21), (131, 65)]),
        ):
            painter.setBrush(QColor(color))
            painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
        pixmap = self._player.current_pixmap
        if not pixmap.isNull():
            painter.drawPixmap(QRectF(-84, -87, 168, 168), pixmap, QRectF(pixmap.rect()))


class MainWindow(QWidget):
    def __init__(self, pet, player, history) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.setObjectName("mainWindow")
        self.setWindowTitle("看山 · 桌面助手")
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setStyleSheet(WIDGET_STYLE)
        self.resize(860, 560)
        self._pages = QStackedWidget(self)
        self._nav = QButtonGroup(self)
        self._nav.idClicked.connect(self.show_page)
        self._pet = pet

        sidebar = QFrame(self)
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(176)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 25, 16, 18)
        side.setSpacing(8)
        name = QLabel("看山", sidebar)
        name.setProperty("role", "title")
        side.addWidget(name)
        caption = QLabel("桌面助手", sidebar)
        caption.setProperty("role", "muted")
        side.addWidget(caption)
        side.addSpacing(22)
        feeding = getattr(getattr(pet, "_app_controller", None), "feeding_controller", None)
        pages = ["首页", "截图历史", "桌宠装扮", "待机设置"]
        if feeding is not None:
            pages.append("知识笔记")
        for index, label in enumerate(pages):
            button = QPushButton(label, sidebar)
            button.setCheckable(True)
            button.setProperty("role", "nav")
            self._nav.addButton(button, index)
            side.addWidget(button)
        side.addStretch()
        hint = QLabel("右键看山可重开窗口", sidebar)
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)
        side.addWidget(hint)
        self.exit_button = QPushButton("退出看山", sidebar)
        self.exit_button.clicked.connect(pet.close)
        side.addWidget(self.exit_button)

        home = self._page("截图问答")
        home.addWidget(_Portrait(player, self), 1)
        self.capture_button = QPushButton("开始截图", self)
        self.capture_button.setProperty("role", "primary")
        self.capture_button.clicked.connect(lambda: pet.begin_desktop_capture(return_to_main=True))
        self.answer_button = QPushButton("查看当前回答", self)
        self.answer_button.clicked.connect(pet._open_current_answer)
        actions = QHBoxLayout()
        actions.addWidget(self.capture_button)
        actions.addWidget(self.answer_button)
        actions.addStretch()
        home.addLayout(actions)
        self.hotkey_status = QLabel(self)
        self.hotkey_status.setProperty("role", "muted")
        self.hotkey_status.setWordWrap(True)
        home.addWidget(self.hotkey_status)
        self.conversation_status = QLabel(self)
        self.conversation_status.setWordWrap(True)
        self.conversation_status.setProperty("role", "muted")
        self.conversation_status.hide()
        home.addWidget(self.conversation_status)

        history_page = self._page("截图历史")
        self.history = None
        if history is not None:
            self.history = ScreenshotHistoryWindow(history, embedded=True, feeding=feeding)
            history_page.addWidget(self.history, 1)
            if feeding is not None:
                self.history.drag_started.connect(pet._start_feeding_drag)
                self.history.drag_finished.connect(pet._finish_feeding_drag)
        else:
            history_page.addWidget(QLabel("截图历史暂不可用"))
            history_page.addStretch()
            self._nav.button(1).setEnabled(False)

        self.outfit_picker = OutfitPicker(embedded=True)
        self.outfit_picker.outfit_selected.connect(pet.switch_outfit)
        self._add_settings_page("桌宠装扮", self.outfit_picker, portrait=_Portrait(player, self))
        self.idle_picker = IdlePreferencePicker(embedded=True)
        self.idle_picker.idle_variant_selected.connect(pet.select_idle_variant)
        self.idle_picker.idle_actions_toggled.connect(pet.set_idle_actions_enabled)
        self._add_settings_page("待机设置", self.idle_picker)
        self.notes = None
        if feeding is not None:
            notes = self._page("知识笔记")
            self.notes = KnowledgeNotesPage(history, feeding, self)
            notes.addWidget(self.notes, 1)
        self._nav.button(0).setChecked(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar)
        layout.addWidget(self._pages, 1)

    def _page(self, name: str) -> QVBoxLayout:
        page = QWidget(self._pages)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(27, 23, 27, 23)
        layout.setSpacing(13)
        title = QLabel(name, page)
        title.setProperty("role", "title")
        layout.addWidget(title)
        self._pages.addWidget(page)
        return layout

    def _add_settings_page(
        self, name: str, picker: QWidget, *, portrait: QWidget | None = None
    ) -> None:
        layout = self._page(name)
        scroll = QScrollArea(self)
        scroll.viewport().setAutoFillBackground(False)
        picker.setAutoFillBackground(False)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(picker)
        scroll.setAlignment(Qt.AlignmentFlag.AlignTop)
        row = QHBoxLayout()
        row.setSpacing(14)
        row.addWidget(scroll, 1)
        if portrait is not None:
            row.addWidget(portrait, 1)
        layout.addLayout(row, 1)

    def show_page(self, index: int) -> None:
        self._nav.button(index).setChecked(True)
        self._pages.setCurrentIndex(index)
        if index == 2:
            self._pet._update_outfit_options()
        elif index == 3:
            self._pet._update_idle_options()

    def closeEvent(self, event) -> None:
        if self.history is not None:
            self.history.close_preview()
        super().closeEvent(event)
