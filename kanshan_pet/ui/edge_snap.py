"""Pure logical-coordinate placement for a released pet window."""

from PySide6.QtCore import QPoint, QRect, QSize


def snap_to_outer_edge(
    position: QPoint,
    size: QSize,
    active_area: QRect,
    all_areas: tuple[QRect, ...],
    threshold: int = 48,
) -> QPoint:
    """Snap near external available-area edges, excluding monitor seams."""
    if active_area.isEmpty() or size.isEmpty():
        return QPoint(position)

    left, top = active_area.left(), active_area.top()
    right = left + max(0, active_area.width() - size.width())
    bottom = top + max(0, active_area.height() - size.height())
    x = min(max(position.x(), left), right)
    y = min(max(position.y(), top), bottom)
    window_y_end = y + size.height()
    window_x_end = x + size.width()

    def shared(vertical: bool, coordinate: int) -> bool:
        for other in all_areas:
            if other == active_area or other.isEmpty():
                continue
            if vertical:
                touching = other.left() == coordinate or other.left() + other.width() == coordinate
                overlapping = other.top() < window_y_end and other.top() + other.height() > y
            else:
                touching = other.top() == coordinate or other.top() + other.height() == coordinate
                overlapping = other.left() < window_x_end and other.left() + other.width() > x
            if touching and overlapping:
                return True
        return False

    if abs(x - left) <= threshold and not shared(True, left):
        x = left
    elif abs(x - right) <= threshold and not shared(True, active_area.left() + active_area.width()):
        x = right
    if abs(y - top) <= threshold and not shared(False, top):
        y = top
    elif abs(y - bottom) <= threshold and not shared(
        False, active_area.top() + active_area.height()
    ):
        y = bottom
    return QPoint(x, y)
