"""Browsable local screenshot history with original-image preview and deletion."""

from __future__ import annotations

from collections.abc import Callable
from uuid import uuid4

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QDrag, QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from kanshan_pet.application.history_controller import HistoryController
from kanshan_pet.domain.history import ScreenshotHistoryItem, ScreenshotId

from .desktop_theme import WIDGET_STYLE, PixelButton
from .feeding_drag import FeedingThumbnail


class _OriginalPreview(QDialog):
    def __init__(self, image: QImage, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("截图原图")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setStyleSheet(WIDGET_STYLE)
        self._original = QPixmap.fromImage(image)
        self._preview = QLabel()
        self._view = QScrollArea(self)
        self._view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._view.setWidget(self._preview)
        self._actual_size = QPushButton("原始像素", self)
        self._actual_size.setCheckable(True)
        self._actual_size.toggled.connect(self._update_image)
        self._view.viewport().installEventFilter(self)
        layout = QVBoxLayout(self)
        tools = QHBoxLayout()
        tools.addWidget(QLabel(f"{image.width()} × {image.height()} 像素", self))
        tools.addStretch()
        tools.addWidget(self._actual_size)
        close = QPushButton("关闭", self)
        close.clicked.connect(self.close)
        tools.addWidget(close)
        layout.addLayout(tools)
        layout.addWidget(self._view, 1)
        size = self.screen().availableGeometry().size()
        self.resize(
            min(max(410, image.width() + 40), size.width() - 50, 1100),
            min(max(290, image.height() + 80), size.height() - 80, 800),
        )

    def eventFilter(self, watched, event) -> bool:
        if (
            event.type() == QEvent.Type.Resize
            and watched == self._view.viewport()
            and not self._actual_size.isChecked()
        ):
            self._update_image()
        return super().eventFilter(watched, event)

    def _update_image(self) -> None:
        physical = self._view.viewport().devicePixelRatioF()
        target = self._view.viewport().size() * physical
        pixmap = QPixmap(self._original)
        if not self._actual_size.isChecked():
            pixmap = pixmap.scaled(
                pixmap.size().boundedTo(target),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        pixmap.setDevicePixelRatio(physical)
        self._preview.setPixmap(pixmap)
        self._preview.resize(pixmap.deviceIndependentSize().toSize())


class ScreenshotHistoryWindow(QWidget):
    drag_started = Signal()
    drag_finished = Signal(bool)

    def __init__(
        self,
        history: HistoryController,
        parent: QWidget | None = None,
        *,
        confirm_delete: Callable[[ScreenshotHistoryItem], bool] | None = None,
        confirm_delete_all: Callable[[], bool] | None = None,
        embedded: bool = False,
        feeding=None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Widget if embedded else Qt.WindowType.Window)
        self.setWindowTitle("截图历史")
        self.resize(440, 500)
        self._embedded = embedded
        self._history = history
        self._feeding = feeding
        self._query_id = ""
        self._turns_id = ""
        self._dragging_thumbnail = False
        self._refresh_after_drag = False
        self._confirm_delete = confirm_delete or self._ask_delete
        self._confirm_delete_all = confirm_delete_all or self._ask_delete_all
        self._delete_all_id = ""
        self._delete_all_notice = ""
        self._thumbnails: dict[ScreenshotId, QLabel] = {}
        self._requested_image_id: ScreenshotId | None = None
        self._preview_id: ScreenshotId | None = None
        self.preview_dialog: QDialog | None = None
        self.status = QLabel("正在读取历史截图…", self)
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("搜索提问、回答或识别文本")
        self.search.setAccessibleName("搜索问答历史")
        self.search.setClearButtonEnabled(True)
        self.search.setMaxLength(4000)
        self.delete_all_button = PixelButton("全部删除", self, tone="rust")
        self.delete_all_button.setToolTip("删除全部本地历史截图及关联问答，保留知识笔记")
        self.delete_all_button.clicked.connect(self._delete_all)
        self._update_delete_all_button()
        self._search_timer = QTimer(self, interval=180, singleShot=True)
        self._search_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(self._queue_search)
        self.search.returnPressed.connect(self.refresh)
        self._details: QDialog | None = None
        self.record_list = QListWidget(self)
        self.record_list.setObjectName("screenshotHistoryList")
        layout = QVBoxLayout(self)
        if embedded:
            layout.setContentsMargins(0, 0, 0, 0)
        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search, 1)
        toolbar.addWidget(self.delete_all_button)
        layout.addLayout(toolbar)
        layout.addWidget(self.status)
        layout.addWidget(self.record_list)
        history.screenshots_listed.connect(self._show_items)
        history.thumbnail_ready.connect(self._show_thumbnail)
        history.screenshot_saved.connect(self._refresh_if_visible)
        history.original_loaded.connect(self._show_original)
        history.screenshot_deleted.connect(self._after_delete)
        history.failed.connect(self._show_error)
        if hasattr(history, "screenshots_searched"):
            history.screenshots_searched.connect(self._show_search)
            history.completed.connect(self._history_operation)
            history.operation_failed.connect(self._operation_failed)
        else:
            self.search.hide()
        if feeding is not None:
            self.feed_status = QLabel(
                "将像素饼干拖给看山并松手，即发送问答文字整理笔记（原图留在本机）。", self
            )
            self.feed_status.setWordWrap(True)
            self.feed_status.setProperty("role", "muted")
            self.cancel_feed = QPushButton("取消投喂", self)
            self.cancel_feed.hide()
            self.cancel_feed.clicked.connect(lambda: feeding.cancel())
            feeding.status.connect(self._feed_status)
            feeding.busy_changed.connect(self._update_delete_all_button)
            actions = QHBoxLayout()
            actions.addWidget(self.feed_status, 1)
            actions.addWidget(self.cancel_feed)
            layout.addLayout(actions)
        if not embedded:
            self.refresh()

    def refresh(self) -> None:
        self._search_timer.stop()
        if self._delete_all_id:
            return
        if self._dragging_thumbnail:
            self._refresh_after_drag = True
            return
        self.status.setText("正在读取历史截图…")
        if hasattr(self._history, "search_screenshots"):
            self._query_id = uuid4().hex
            self._history.search_screenshots(self.search.text(), self._query_id)
        else:
            self._history.list_screenshots()

    def _queue_search(self) -> None:
        if self._delete_all_id:
            return
        self._query_id = ""
        self.status.setText("正在搜索问答…")
        self.record_list.setEnabled(False)
        self._search_timer.start()

    def _show_search(self, request_id: str, items) -> None:
        if request_id == self._query_id:
            self.record_list.setEnabled(True)
            self._show_items(items)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._embedded:
            self.refresh()

    def hideEvent(self, event) -> None:
        self._search_timer.stop()
        self._query_id = ""
        if self._dragging_thumbnail:
            QDrag.cancel()
        self.close_preview()
        if self._embedded and not self._dragging_thumbnail:
            self._thumbnails.clear()
            self.record_list.clear()
        super().hideEvent(event)

    def _refresh_if_visible(self) -> None:
        if self.isVisible():
            self.refresh()

    def closeEvent(self, event) -> None:
        self.close_preview()
        super().closeEvent(event)

    def close_preview(self) -> None:
        self._turns_id = ""
        if self._details is not None:
            self._details.close()
            self._details = None
        self._requested_image_id = None
        if self.preview_dialog is not None:
            dialog = self.preview_dialog
            self.preview_dialog = None
            self._preview_id = None
            dialog.close()

    def _show_items(self, items) -> None:
        if self._delete_all_id:
            return
        if self._dragging_thumbnail:
            self._refresh_after_drag = True
            return
        if self._embedded and not self.isVisible():
            return
        self.record_list.clear()
        self._thumbnails.clear()
        for item in items:
            row = QWidget(self.record_list)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(6, 4, 6, 4)
            if self._feeding is not None:
                thumb = FeedingThumbnail(item.id, row)
                thumb.drag_started.connect(self._start_drag)
                thumb.drag_finished.connect(self._finish_drag)
            else:
                thumb = QLabel("缩略图加载中", row)
            thumb.setFixedSize(148, 85)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setStyleSheet("background: #e7eee6; border-radius: 6px; color: #53685e;")
            self._thumbnails[item.id] = thumb
            summary = (
                f"{item.created_at.astimezone():%Y-%m-%d %H:%M:%S}\n"
                f"{item.width} × {item.height} 像素"
            )
            if item.turn_count:
                summary += f" · {item.turn_count} 轮问答\n{item.question_preview}"
            label = QLabel(summary, row)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            open_button = QPushButton("查看", row)
            delete_button = QPushButton("删除", row)
            open_button.clicked.connect(lambda _checked=False, value=item.id: self._open(value))
            delete_button.clicked.connect(lambda _checked=False, value=item: self._delete(value))
            row_layout.addWidget(thumb)
            details = QVBoxLayout()
            details.setContentsMargins(0, 0, 0, 0)
            details.setSpacing(4)
            details.addWidget(label)
            if self._feeding is not None:
                badge = QLabel(
                    "已投喂" if item.fed else "未投喂" if item.turn_count else "暂无问答", row
                )
                badge.setObjectName("feedingStatusBadge")
                badge.setToolTip(
                    "本轮对话已有知识笔记；再次投喂不会重复生成。"
                    if item.fed
                    else "投喂后自动整理并保存知识笔记。"
                )
                badge.setStyleSheet(
                    "QLabel { border-radius: 7px; padding: 3px 9px; "
                    + (
                        "background: #d9ebdf; color: #25654e;"
                        if item.fed
                        else "background: #edf0eb; color: #53685e;"
                    )
                    + " }"
                )
                details.addWidget(badge, alignment=Qt.AlignmentFlag.AlignLeft)
            row_layout.addLayout(details, 1)
            row_layout.addWidget(open_button)
            if item.turn_count:
                turns_button = QPushButton("问答", row)
                turns_button.clicked.connect(
                    lambda _checked=False, value=item.id: self._open_turns(value)
                )
                row_layout.addWidget(turns_button)
            row_layout.addWidget(delete_button)
            list_item = QListWidgetItem()
            list_item.setSizeHint(row.sizeHint())
            self.record_list.addItem(list_item)
            self.record_list.setItemWidget(list_item, row)
        if self.search.text().strip():
            self.status.setText(f"显示 {len(items)} 张匹配截图" if items else "没有匹配的问答")
        else:
            self.status.setText(f"显示 {len(items)} 张截图" if items else "没有已保存的截图")
        if self._delete_all_notice:
            self.status.setText(self._delete_all_notice)
            self._delete_all_notice = ""

    def _open_turns(self, screenshot_id: ScreenshotId) -> None:
        self.close_preview()
        self._turns_id = uuid4().hex
        self.status.setText("正在读取问答…")
        self._history.load_turns(screenshot_id, self._turns_id)

    def _history_operation(self, name: str, request_id: str, result: object) -> None:
        if name == "delete_all_screenshots" and request_id == self._delete_all_id:
            self._finish_delete_all(int(result))
        elif name in ("save_turn", "save_note", "delete_note"):
            self._refresh_if_visible()
        elif name == "load_turns" and self.isVisible() and request_id == self._turns_id:
            self._turns_id = ""
            if not result:
                self.status.setText("这张截图的问答已不存在")
                return
            dialog = QDialog(self)
            dialog.setWindowTitle("截图问答")
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
            dialog.resize(620, 470)
            layout = QVBoxLayout(dialog)
            reader = QPlainTextEdit(dialog)
            reader.setReadOnly(True)
            first = result[0]
            sections = []
            if first.material:
                sections.append(f"已确认的识别文本\n{first.material}")
            if first.intent:
                sections.append(f"意图 · {first.intent}")
            for index, turn in enumerate(result, 1):
                question = turn.question or turn.intent or "请解读材料"
                sections.append(f"第 {index} 轮提问\n{question}\n\n回答\n{turn.answer}")
            reader.setPlainText("\n\n".join(sections))
            layout.addWidget(reader)
            close = QPushButton("关闭", dialog)
            close.clicked.connect(dialog.close)
            layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
            self._details = dialog
            dialog.finished.connect(dialog.deleteLater)
            dialog.finished.connect(lambda: setattr(self, "_details", None))
            dialog.open()
            self.status.setText(f"已读取 {len(result)} 轮问答")

    def _operation_failed(self, name: str, request_id: str) -> None:
        if name == "delete_all_screenshots" and request_id == self._delete_all_id:
            self._finish_delete_all(None)
            return
        if not self.isVisible():
            return
        if name == "search" and request_id == self._query_id:
            self.record_list.setEnabled(True)
            self.status.setText("截图历史读取失败，请重试。")
        elif name == "load_turns" and request_id == self._turns_id:
            self.status.setText("问答读取失败，请重试。")
        elif name == "save_turn":
            self.status.setText("回答已收到，问答历史保存失败。")

    def _start_drag(self) -> None:
        self._dragging_thumbnail = True
        self._update_delete_all_button()
        self.feed_status.setText("在看山身上松手即发送问答文字，按 Esc 取消。")
        self.drag_started.emit()

    def _finish_drag(self, dropped: bool) -> None:
        self._dragging_thumbnail = False
        self._update_delete_all_button()
        if not dropped:
            self.feed_status.setText("已取消拖放。请拖到看山身上再松手。")
        self.drag_finished.emit(dropped)
        if self._refresh_after_drag and self.isVisible():
            self._refresh_after_drag = False
            self._search_timer.start(0)

    def _feed_status(self, message: str) -> None:
        self.feed_status.setText(message)
        self.cancel_feed.setVisible(self._feeding.can_cancel)

    def _show_thumbnail(self, screenshot_id: ScreenshotId, image: QImage | None) -> None:
        label = self._thumbnails.get(screenshot_id)
        if label is None:
            return
        if image is None or image.isNull():
            label.setText("原图无法读取")
            return
        pixmap = QPixmap.fromImage(image)
        physical = label.devicePixelRatioF()
        pixmap = pixmap.scaled(
            label.size() * physical,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        pixmap.setDevicePixelRatio(physical)
        label.setPixmap(pixmap)

    def _open(self, screenshot_id: ScreenshotId) -> None:
        self._requested_image_id = screenshot_id
        self.status.setText("正在读取原图…")
        self._history.load_original(screenshot_id)

    def _show_original(self, screenshot_id: ScreenshotId, image: QImage | None) -> None:
        if not self.isVisible() or screenshot_id != self._requested_image_id:
            return
        self._requested_image_id = None
        if image is None or image.isNull():
            self.status.setText("原图无法读取，可能已损坏或被移除")
            return
        self.close_preview()
        dialog = _OriginalPreview(image, self)
        self.preview_dialog = dialog
        self._preview_id = screenshot_id
        dialog.finished.connect(lambda: self._clear_preview(dialog))
        dialog.show()
        self.status.setText("已读取截图原图")

    def _delete(self, item: ScreenshotHistoryItem) -> None:
        if not self._delete_all_id and self._confirm_delete(item):
            self._history.delete_screenshot(item.id)

    def _update_delete_all_button(self, *_args) -> None:
        self.delete_all_button.setEnabled(
            hasattr(self._history, "delete_all_screenshots")
            and not self._delete_all_id
            and not self._dragging_thumbnail
            and not getattr(self._feeding, "busy", False)
        )

    def _delete_all(self) -> None:
        if not self.delete_all_button.isEnabled() or not self._confirm_delete_all():
            return
        if not self.delete_all_button.isEnabled():
            return
        self._delete_all_id = uuid4().hex
        self._delete_all_notice = ""
        self._search_timer.stop()
        self._query_id = ""
        self.close_preview()
        self.search.setEnabled(False)
        self.record_list.setEnabled(False)
        self._update_delete_all_button()
        self.status.setText("正在删除全部历史截图…")
        self._history.delete_all_screenshots(self._delete_all_id)

    def _finish_delete_all(self, count: int | None) -> None:
        self._delete_all_id = ""
        self.search.setEnabled(True)
        self.record_list.setEnabled(True)
        self._update_delete_all_button()
        if count is None:
            self._delete_all_notice = "全部删除失败或清理未完成，请检查历史记录，必要时重启后重试。"
        else:
            self._thumbnails.clear()
            self.record_list.clear()
            self._delete_all_notice = f"已删除 {count} 张历史截图及关联问答。"
        self.status.setText(self._delete_all_notice)
        if self.isVisible():
            self.refresh()

    def _ask_delete_all(self) -> bool:
        answer = QMessageBox.warning(
            self,
            "全部删除",
            "确定删除全部历史截图及关联问答吗？\n"
            "包括当前搜索结果之外的记录，此操作无法撤销。\n"
            "已生成的知识笔记会保留。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _after_delete(self, screenshot_id: ScreenshotId, success: bool) -> None:
        if self._requested_image_id == screenshot_id:
            self._requested_image_id = None
        if self._preview_id == screenshot_id and self.preview_dialog is not None:
            self.preview_dialog.close()
        if not self.isVisible() or self._delete_all_id:
            return
        self.status.setText("已删除截图" if success else "截图记录已不存在")
        self.refresh()

    def _show_error(self, operation: str, message: str) -> None:
        if not self.isVisible() or self._delete_all_id:
            return
        self.status.setText(f"{operation}失败：{message}")
        if operation == "delete":
            self.refresh()

    def _ask_delete(self, item: ScreenshotHistoryItem) -> bool:
        answer = QMessageBox.question(
            self,
            "删除截图",
            f"删除 {item.created_at.astimezone():%Y-%m-%d %H:%M:%S} 的截图及关联问答？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _clear_preview(self, dialog: QDialog) -> None:
        if self.preview_dialog is dialog:
            self.preview_dialog = None
            self._preview_id = None
