from kanshan_pet.ui.bubble_geometry import bubble_rect_for_anchor
from PySide6.QtCore import QRect, QSize


def test_bubble_avoids_pet_when_space_exists():
    area = QRect(0, 0, 1000, 800)
    for anchor in (QRect(400, 400, 128, 128), QRect(0, 0, 128, 128), QRect(872, 672, 128, 128)):
        bubble = bubble_rect_for_anchor(anchor, QSize(260, 120), area)
        assert area.contains(bubble)
        assert not bubble.intersects(anchor)


def test_negative_area_and_oversized_bubble_stay_within_area():
    area = QRect(-1200, -100, 300, 180)
    bubble = bubble_rect_for_anchor(QRect(-1100, -50, 128, 128), QSize(400, 300), area)
    assert area.contains(bubble)
    assert bubble.size() == area.size()


def test_empty_area_has_safe_result():
    assert bubble_rect_for_anchor(QRect(0, 0, 128, 128), QSize(200, 100), QRect()).isEmpty()
