from datetime import UTC, datetime

import pytest
from kanshan_pet.domain.history import ScreenshotHistoryItem, ScreenshotId


def test_screenshot_id_rejects_empty_value() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        ScreenshotId("")


def test_history_item_requires_utc_timestamp_and_safe_relative_path() -> None:
    created_at = datetime(2026, 1, 1, tzinfo=UTC)

    item = ScreenshotHistoryItem(
        ScreenshotId("record-1"), created_at, "screenshots/record-1.png", 12, 8
    )

    assert item.created_at == created_at
    with pytest.raises(ValueError):
        ScreenshotHistoryItem(ScreenshotId("x"), datetime.now(), "screenshots/x.png", 1, 1)
    with pytest.raises(ValueError):
        ScreenshotHistoryItem(ScreenshotId("x"), created_at, "../outside.png", 1, 1)
