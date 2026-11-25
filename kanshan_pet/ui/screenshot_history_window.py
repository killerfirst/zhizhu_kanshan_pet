"""Browsable local screenshot history with original-image preview and single delete."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from kanshan_pet.application.history_controller import HistoryController
from kanshan_pet.domain.history import ScreenshotHistoryItem, ScreenshotId


class ScreenshotHistoryWindow(QWidget):
    def __init__(
        self,
        history: HistoryController,
        parent: QWidget | None = None,
        *,
        confirm_delete: Callable[[ScreenshotHistoryItem], bool] | None = None,
    ) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("截图历史")
        self.resize(440, 500)
        self._history = history
        self._confirm_delete = confirm_delete or self._ask_delete
        self._items: dict[str, ScreenshotHistoryItem] = {}
        self._requested_image_id: ScreenshotId | None = None
        self.preview_dialog: QDialog | None = None
        self.status = QLabel("正在读取历史截图…", self)
        self.record_list = QListWidget(self)
        self.record_list.setObjectName("screenshotHistoryList")
        layout = QVBoxLayout(self)
        layout.addWidget(self.status)
        layout.addWidget(self.record_list)
        history.screenshots_listed.connect(self._show_items)
        history.original_loaded.connect(self._show_original)
        history.screenshot_deleted.connect(self._after_delete)
        history.failed.connect(self._show_error)
        self.refresh()

    def refresh(self) -> None:
        self.status.setText("正在读取历史截图…")
        self._history.list_screenshots()

    def closeEvent(self, event) -> None:
        self._requested_image_id = None
        if self.preview_dialog is not None:
            self.preview_dialog.close()
            self.preview_dialog = None
        super().closeEvent(event)

    def _show_items(self, items) -> None:
        self.record_list.clear()
        self._items.clear()
        for item in items:
            self._items[item.id.value] = item
            row = QWidget(self.record_list)
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(6, 4, 6, 4)
            label = QLabel(item.created_at.astimezone().strftime("%Y-%m-%d %H:%M:%S"), row)
            open_button = QPushButton("查看", row)
            delete_button = QPushButton("删除", row)
            open_button.clicked.connect(lambda _checked=False, value=item.id: self._open(value))
            delete_button.clicked.connect(lambda _checked=False, value=item: self._delete(value))
            row_layout.addWidget(label, 1)
            row_layout.addWidget(open_button)
            row_layout.addWidget(delete_button)
            list_item = QListWidgetItem()
            list_item.setSizeHint(row.sizeHint())
            self.record_list.addItem(list_item)
            self.record_list.setItemWidget(list_item, row)
        self.status.setText("没有已保存的截图" if not items else f"共 {len(items)} 张截图")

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
        dialog = QDialog(self)
        dialog.setWindowTitle("截图原图")
        dialog.resize(min(image.width() + 32, 1100), min(image.height() + 32, 800))
        layout = QVBoxLayout(dialog)
        preview = QLabel(dialog)
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setPixmap(
            QPixmap.fromImage(image).scaled(
                dialog.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        layout.addWidget(preview)
        self.preview_dialog = dialog
        dialog.finished.connect(lambda: self._clear_preview(dialog))
        dialog.show()
        self.status.setText(f"已打开截图 {screenshot_id.value[:8]}")

    def _delete(self, item: ScreenshotHistoryItem) -> None:
        if self._confirm_delete(item):
            self._history.delete_screenshot(item.id)

    def _after_delete(self, _screenshot_id: ScreenshotId, success: bool) -> None:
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
