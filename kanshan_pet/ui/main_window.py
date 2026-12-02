"""Independent desktop control window with an embedded local history page."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .desktop_theme import UI_ASSETS, WIDGET_STYLE, PixelButton, style_native_caption
from .idle_preference_picker import IdlePreferencePicker
from .knowledge_notes_page import KnowledgeNotesPage
from .outfit_picker import OutfitPicker
from .screenshot_history_window import ScreenshotHistoryWindow
from .windows_hotkey import HOTKEY_TEXT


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
        painter.setBrush(QColor("#f4e5ca"))
        painter.drawRoundedRect(QRectF(self.rect()), 14, 14)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.setBrush(QColor("#fff9e7"))
        painter.drawEllipse(QPointF(77, -47), 23, 23)
        for color, points in (
            ("#e1c89d", [(-132, 65), (-54, -39), (33, 65)]),
            ("#d9b57e", [(-32, 65), (51, -21), (131, 65)]),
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
        self.resize(780, 457)
        self._pages = QStackedWidget(self)
        self._nav = QButtonGroup(self)
        self._nav.idClicked.connect(self.show_page)
        self._pet = pet

        sidebar = QFrame(self)
        sidebar.setObjectName("sidebar")
        self._sidebar = sidebar
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(17, 25, 17, 19)
        side.setSpacing(8)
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
        divider = QFrame(sidebar)
        divider.setObjectName("navDivider")
        divider.setFrameShape(QFrame.Shape.HLine)
        side.addWidget(divider)
        self.exit_button = QPushButton("退出看山", sidebar)
        self.exit_button.clicked.connect(pet.close)
        side.addWidget(self.exit_button)

        home = self._page("截图问答")
        home.addStretch(2)
        self._hero_widget = QWidget(self)
        self._hero_widget.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._hero = QBoxLayout(QBoxLayout.Direction.LeftToRight, self._hero_widget)
        self._hero.setContentsMargins(0, 0, 0, 0)
        self._hero.setSpacing(24)
        self._hero.addStretch(1)
        self._home_portrait = QLabel(self._hero_widget)
        self._home_portrait.setAccessibleName("经典像素看山")
        self._home_sprite = QPixmap(str(UI_ASSETS / "kanshan-pixel.png"))
        self._hero.addWidget(self._home_portrait, alignment=Qt.AlignmentFlag.AlignCenter)
        self._hero_compact: bool | None = None
        actions = QVBoxLayout()
        actions.setSpacing(13)
        self.capture_button = PixelButton("开始截图", self)
        self.capture_button.setProperty("role", "hero")
        self.capture_button.clicked.connect(lambda: pet.begin_desktop_capture(return_to_main=True))
        actions.addWidget(self.capture_button)
        self.hotkey_status = QLabel(self)
        self.hotkey_status.setProperty("role", "muted")
        self.hotkey_status.setWordWrap(True)
        self.hotkey_status.setMaximumWidth(236)
        self.hotkey_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        actions.addWidget(self.hotkey_status)
        self._hotkey_keys = QWidget(self)
        keys = QHBoxLayout(self._hotkey_keys)
        keys.setContentsMargins(0, 0, 0, 0)
        keys.setSpacing(5)
        for component in HOTKEY_TEXT.split():
            key = QLabel(component, self._hotkey_keys)
            key.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if component != "+":
                key.setProperty("role", "key")
            keys.addWidget(key)
        self._hotkey_keys.setAccessibleName(f"全局快捷键 {HOTKEY_TEXT}")
        self._hotkey_keys.hide()
        actions.addWidget(self._hotkey_keys, alignment=Qt.AlignmentFlag.AlignHCenter)
        actions.addSpacing(5)
        self.answer_button = QPushButton("查看当前回答", self)
        self.answer_button.clicked.connect(pet._open_current_answer)
        actions.addWidget(self.answer_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        self._hero.addLayout(actions)
        self._hero.setAlignment(actions, Qt.AlignmentFlag.AlignCenter)
        self._hero.addStretch(1)
        home.addWidget(self._hero_widget)
        home.addStretch(4)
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
        self._reflow_home()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._reflow_home()

    def _reflow_home(self) -> None:
        compact = self.width() < 620
        if compact == self._hero_compact:
            return
        self._hero_compact = compact
        self._sidebar.setFixedWidth(144 if compact else 172)
        self._hero.setDirection(
            QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
        )
        self._hero.setSpacing(10 if compact else 24)
        art_size = QSize(82, 98) if compact else QSize(136, 176)
        self._home_portrait.setPixmap(
            self._home_sprite.scaled(
                art_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
        )

    def set_hotkey_status(self, status: str) -> None:
        self.hotkey_status.setText(status)
        self.hotkey_status.setVisible(bool(status) and status != HOTKEY_TEXT)
        self._hotkey_keys.setVisible(status == HOTKEY_TEXT)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        style_native_caption(self)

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
