"""Edge snapping uses logical screen geometry and only external edges."""

import pytest
from kanshan_pet.ui.edge_snap import snap_to_outer_edge
from PySide6.QtCore import QPoint, QRect, QSize


@pytest.mark.parametrize(
    ("position", "expected"),
    [
        (QPoint(48, 200), QPoint(0, 200)),
        (QPoint(49, 200), QPoint(49, 200)),
        (QPoint(824, 200), QPoint(872, 200)),
        (QPoint(823, 200), QPoint(823, 200)),
        (QPoint(200, 48), QPoint(200, 0)),
        (QPoint(200, 49), QPoint(200, 49)),
        (QPoint(200, 624), QPoint(200, 672)),
        (QPoint(200, 623), QPoint(200, 623)),
        (QPoint(48, 48), QPoint(0, 0)),
    ],
)
def test_threshold_and_corners(position, expected):
    area = QRect(0, 0, 1000, 800)
    assert snap_to_outer_edge(position, QSize(128, 128), area, (area,)) == expected


def test_negative_coordinates_and_shared_seams():
    left = QRect(-1200, -100, 1200, 800)
    right = QRect(0, -100, 1000, 800)
    size = QSize(128, 128)
    assert snap_to_outer_edge(QPoint(-1190, -90), size, left, (left, right)) == QPoint(-1200, -100)
    assert snap_to_outer_edge(QPoint(-137, 100), size, left, (left, right)) == QPoint(-137, 100)
    assert snap_to_outer_edge(QPoint(12, 100), size, right, (left, right)) == QPoint(12, 100)


def test_partial_seam_only_blocks_overlapping_segment():
    active = QRect(0, 0, 1000, 800)
    neighbor = QRect(1000, 400, 1000, 400)
    size = QSize(128, 128)
    assert snap_to_outer_edge(QPoint(860, 100), size, active, (active, neighbor)) == QPoint(
        872, 100
    )
    assert snap_to_outer_edge(QPoint(860, 600), size, active, (active, neighbor)) == QPoint(
        860, 600
    )


def test_small_or_invalid_area_is_safe():
    size = QSize(128, 128)
    area = QRect(0, 0, 80, 80)
    assert snap_to_outer_edge(QPoint(10, 10), size, area, (area,)) == QPoint(0, 0)
    assert snap_to_outer_edge(QPoint(10, 10), size, QRect(), ()) == QPoint(10, 10)
