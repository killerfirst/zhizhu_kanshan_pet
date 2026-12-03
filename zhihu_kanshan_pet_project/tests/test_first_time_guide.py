from kanshan_pet.ui.first_time_guide import FirstTimeGuide
from PySide6.QtCore import QRect


def test_guide_text_and_two_actions(qt_app):
    guide = FirstTimeGuide()
    captures, dismissals = [], []
    guide.capture_requested.connect(lambda: captures.append(True))
    guide.dismiss_requested.connect(lambda: dismissals.append(True))
    guide.show_at(QRect(50, 50, 128, 128), QRect(0, 0, 600, 400))
    qt_app.processEvents()
    assert guide.isVisible()
    assert "截图识别" in guide.message.text()
    assert "选区" in guide.message.text()
    guide.capture_button.click()
    guide.dismiss_button.click()
    assert captures == [True]
    assert dismissals == [True]
    guide.close()


def test_clamped_near_corners_and_repositions(qt_app):
    guide = FirstTimeGuide()
    available = QRect(0, 0, 640, 480)
    positions = []
    for x, y in [(0, 0), (512, 0), (0, 352), (512, 352)]:
        guide.show_at(QRect(x, y, 128, 128), available)
        qt_app.processEvents()
        assert available.contains(guide.geometry())
        positions.append(guide.pos())
    assert len(set(positions)) > 1
    guide.close()
    qt_app.processEvents()
    assert not guide.isVisible()


def test_narrow_available_area_keeps_buttons_accessible(qt_app):
    guide = FirstTimeGuide()
    available = QRect(0, 0, 250, 220)
    guide.show_at(QRect(190, 120, 60, 60), available)
    qt_app.processEvents()
    assert available.contains(guide.geometry())
    assert guide.capture_button.isVisible()
    assert guide.dismiss_button.isVisible()
    guide.close()
