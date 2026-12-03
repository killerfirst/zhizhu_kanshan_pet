from kanshan_pet.ui.capture_overlay import CaptureOverlay
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtTest import QTest


class FakeScreen:
    def __init__(self, image: QImage, dpr: float = 1.0) -> None:
        self.image = image
        self.dpr = dpr
        self.grab_count = 0

    def geometry(self):
        return self.image.rect()

    def devicePixelRatio(self):
        return self.dpr

    def grabWindow(self, window=0):
        self.grab_count += 1
        return QPixmap.fromImage(self.image)


def _screen() -> FakeScreen:
    image = QImage(100, 80, QImage.Format.Format_RGB32)
    image.fill(QColor("#1478b8"))
    return FakeScreen(image)


def test_selection_emits_copied_non_empty_image(qt_app):
    screen = _screen()
    overlay = CaptureOverlay(screen)
    captured = []
    cancelled = []
    overlay.captured.connect(captured.append)
    overlay.cancelled.connect(lambda: cancelled.append(True))
    overlay.begin()
    qt_app.processEvents()

    QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(10, 10))
    QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(29, 19))
    qt_app.processEvents()

    assert screen.grab_count == 1
    assert len(captured) == 1
    assert captured[0].size().width() == 20
    assert captured[0].size().height() == 10
    assert captured[0].pixelColor(0, 0).name() == "#1478b8"
    assert not cancelled
    overlay.close()


def test_escape_cancels_without_emitting_image(qt_app):
    overlay = CaptureOverlay(_screen())
    captured = []
    cancelled = []
    overlay.captured.connect(captured.append)
    overlay.cancelled.connect(lambda: cancelled.append(True))
    overlay.begin()
    qt_app.processEvents()

    QTest.keyClick(overlay, Qt.Key.Key_Escape)
    qt_app.processEvents()

    assert not captured
    assert cancelled == [True]
    assert not overlay.isVisible()


def test_fractional_dpr_crop_rounds_outward(qt_app):
    image = QImage(125, 100, QImage.Format.Format_RGB32)
    image.fill(QColor("#2468ac"))
    overlay = CaptureOverlay(FakeScreen(image, dpr=1.25))
    captured = []
    overlay.captured.connect(captured.append)
    overlay.begin()
    qt_app.processEvents()

    QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
    QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(4, 3))
    qt_app.processEvents()

    assert len(captured) == 1
    assert captured[0].size().width() == 6
    assert captured[0].size().height() == 4
    overlay.close()
