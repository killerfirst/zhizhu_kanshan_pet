"""Speech bubble placement adapted from dsh-pet-indesktop.

Copyright (c) 2026 Merzlin. MIT License; see licenses/dsh-pet-indesktop-MIT.txt.
Source: pet/speech_bubble_text.py:bubble_rect_for_anchor at
34d810b1eadd98d00e7cb9b3b51428a45b5bf03e.
Adaptations: constrain oversized bubbles, remove unused placement modes, and
return an empty rectangle when no available screen area exists.
"""

from PySide6.QtCore import QPoint, QRect, QSize


def bubble_rect_for_anchor(anchor_rect: QRect, bubble_size: QSize, available: QRect) -> QRect:
    """Place a bubble on screen, avoiding the pet when space permits."""
    if available.isEmpty():
        return QRect()
    size = QSize(
        min(bubble_size.width(), available.width()),
        min(bubble_size.height(), available.height()),
    )
    width, height = size.width(), size.height()
    centered_x = anchor_rect.center().x() - width // 2
    left_x = anchor_rect.left() - width + max(24, anchor_rect.width() // 3)
    right_x = anchor_rect.right() - max(24, anchor_rect.width() // 3)
    above_y = anchor_rect.top() - height - 12
    candidates = [
        QPoint(centered_x, above_y),
        QPoint(left_x, above_y),
        QPoint(right_x, above_y),
        QPoint(anchor_rect.right() + 12, anchor_rect.center().y() - height // 2),
        QPoint(anchor_rect.left() - width - 12, anchor_rect.center().y() - height // 2),
        QPoint(centered_x, anchor_rect.bottom() + 12),
    ]
    for point in candidates:
        candidate = QRect(point, size)
        if available.contains(candidate) and not candidate.intersects(anchor_rect):
            return candidate

    best = None
    best_overlap = None
    for point in candidates:
        x = min(max(point.x(), available.left()), available.right() - width + 1)
        y = min(max(point.y(), available.top()), available.bottom() - height + 1)
        candidate = QRect(QPoint(x, y), size)
        overlap = candidate.intersected(anchor_rect)
        area = max(0, overlap.width()) * max(0, overlap.height())
        if best is None or area < best_overlap:
            best, best_overlap = candidate, area
    return best or QRect(available.topLeft(), size)
