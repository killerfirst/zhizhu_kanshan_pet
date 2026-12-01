"""Browsable local screenshot history with original-image preview and single delete."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from kanshan_pet.application.history_controller import HistoryController
from kanshan_pet.domain.history import ScreenshotHistoryItem, ScreenshotId

from .desktop_theme import WIDGET_STYLE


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
    def __init__(
        self,
        history: HistoryController,
        parent: QWidget | None = None,
        *,
        confirm_delete: Callable[[ScreenshotHistoryItem], bool] | None = None,
        embedded: bool = False,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Widget if embedded else Qt.WindowType.Window)
        self.setWindowTitle("截图历史")
        self.resize(440, 500)
        self._embedded = embedded
        self._history = history
        self._confirm_delete = confirm_delete or self._ask_delete
        self._thumbnails: dict[ScreenshotId, QLabel] = {}
        self._requested_image_id: ScreenshotId | None = None
        self._preview_id: ScreenshotId | None = None
        self.preview_dialog: QDialog | None = None
        self.status = QLabel("正在读取历史截图…", self)
        self.record_list = QListWidget(self)
        self.record_list.setObjectName("screenshotHistoryList")
        layout = QVBoxLayout(self)
        if embedded:
            layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.status)
        layout.addWidget(self.record_list)
        history.screenshots_listed.connect(self._show_items)
        history.thumbnail_ready.connect(self._show_thumbnail)
        history.screenshot_saved.connect(self._refresh_if_visible)
        history.original_loaded.connect(self._show_original)
        history.screenshot_deleted.connect(self._after_delete)
        history.failed.connect(self._show_error)
        if not embedded:
            self.refresh()

    def refresh(self) -> None:
        self.status.setText("正在读取历史截图…")
        self._history.list_screenshots()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._embedded:
            self.refresh()

    def hideEvent(self, event) -> None:
        self.close_preview()
        if self._embedded:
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
        self._requested_image_id = None
        if self.preview_dialog is not None:
            dialog = self.preview_dialog
            self.preview_dialog = None
            self._preview_id = None
            dialog.close()

    def _show_items(self, items) -> None:
        if self._embedded and not self.isVisible():
            return
        self.record_list.clear()
        self._thumbnails.clear()
        for item in items:
            row = QWidget(self.record_list)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(6, 4, 6, 4)
            thumb = QLabel("缩略图加载中", row)
            thumb.setFixedSize(148, 85)
            thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb.setStyleSheet("background: #e7eee6; border-radius: 6px; color: #53685e;")
            self._thumbnails[item.id] = thumb
            label = QLabel(
                f"{item.created_at.astimezone():%Y-%m-%d %H:%M:%S}\n"
                f"{item.width} × {item.height} 像素",
                row,
            )
            open_button = QPushButton("查看", row)
            delete_button = QPushButton("删除", row)
            open_button.clicked.connect(lambda _checked=False, value=item.id: self._open(value))
            delete_button.clicked.connect(lambda _checked=False, value=item: self._delete(value))
            row_layout.addWidget(thumb)
            row_layout.addWidget(label, 1)
            row_layout.addWidget(open_button)
            row_layout.addWidget(delete_button)
            list_item = QListWidgetItem()
            list_item.setSizeHint(row.sizeHint())
            self.record_list.addItem(list_item)
            self.record_list.setItemWidget(list_item, row)
        self.status.setText("没有已保存的截图" if not items else f"共 {len(items)} 张截图")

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
        if self._confirm_delete(item):
            self._history.delete_screenshot(item.id)

    def _after_delete(self, screenshot_id: ScreenshotId, success: bool) -> None:
        if self._requested_image_id == screenshot_id:
            self._requested_image_id = None
        if self._preview_id == screenshot_id and self.preview_dialog is not None:
            self.preview_dialog.close()
        if not self.isVisible():
            return
        self.status.setText("已删除截图" if success else "截图记录已不存在")
        self._history.list_screenshots()

    def _show_error(self, operation: str, message: str) -> None:
        if not self.isVisible():
            return
        self.status.setText(f"{operation}失败：{message}")
        if operation == "delete":
            self._history.list_screenshots()

    def _ask_delete(self, item: ScreenshotHistoryItem) -> bool:
        answer = QMessageBox.question(
            self,
            "删除截图",
            f"确定删除 {item.created_at.astimezone().strftime('%Y-%m-%d %H:%M:%S')} 这张截图吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _clear_preview(self, dialog: QDialog) -> None:
        if self.preview_dialog is dialog:
            self.preview_dialog = None
            self._preview_id = None
