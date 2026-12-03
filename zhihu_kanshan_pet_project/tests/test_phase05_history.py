import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from kanshan_pet.domain.conversation import follow_up_text, note_source_digest, note_text
from kanshan_pet.domain.history import QuestionTurn, ScreenshotId
from kanshan_pet.infrastructure.history.sqlite_history_repository import SqliteHistoryRepository
from PySide6.QtGui import QColor, QImage


def _legacy_history(tmp_path, captured, *, fail_migration=False):
    screenshot_id = ScreenshotId("c" * 32)
    png = tmp_path / "screenshots" / f"{screenshot_id.value}.png"
    png.parent.mkdir()
    image = QImage(32, 24, QImage.Format.Format_RGB32)
    image.fill(QColor("#547660"))
    assert image.save(str(png))
    with sqlite3.connect(tmp_path / "history.sqlite3") as old:
        old.execute(
            "CREATE TABLE screenshots (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, "
            "relative_path TEXT NOT NULL UNIQUE, width INTEGER NOT NULL CHECK(width > 0), "
            "height INTEGER NOT NULL CHECK(height > 0))"
        )
        old.execute(
            "INSERT INTO screenshots VALUES (?, ?, ?, 32, 24)",
            (screenshot_id.value, captured.isoformat(), png.relative_to(tmp_path).as_posix()),
        )
        if fail_migration:
            old.execute("CREATE TABLE notes (unrelated TEXT)")
    return screenshot_id, png


def test_legacy_history_fts_and_note_independence(tmp_path):
    now = datetime(2026, 12, 2, tzinfo=UTC)
    previous, png = _legacy_history(tmp_path, now - timedelta(days=89))
    original = png.read_bytes()
    repo = SqliteHistoryRepository(tmp_path, clock=lambda: now)
    try:
        assert repo.list_screenshots()[0].id == previous
        assert repo.load_turns(previous) == ()
        assert png.read_bytes() == original
        repo.save_turn(
            previous,
            QuestionTurn(
                "如何理解条件概率？", "当条件事件概率为正时才可使用。", "样本空间与条件事件", "解释"
            ),
        )
        repo.save_turn(previous, QuestionTurn("有什么反例", "零概率的事件无法直接作为条件。"))
        repo.save_note("note", "概率复习笔记", "digest")
        image = repo.load_original(previous)
        recent = repo.save_screenshot(image)
        repo.save_turn(recent, QuestionTurn("什么是二叉树", "每个节点最多有两个孩子"))
        for query in ("概率", "当条件事件概率为正时才可使用。", "零概率的事件", "样本空间", "解释"):
            assert [item.id for item in repo.list_screenshots(query=query)] == [previous]
        assert repo.list_screenshots(query='" AND 条件 []') == ()
        assert [turn.question for turn in repo.load_turns(previous)] == [
            "如何理解条件概率？",
            "有什么反例",
        ]
        assert repo.delete_screenshot(recent)
        assert repo.list_screenshots(query="二叉") == ()
        assert repo.load_turns(recent) == ()
        now += timedelta(days=2)
        assert repo.list_screenshots() == ()
        assert not png.exists()
        assert repo.list_screenshots(query="条件") == ()
        assert repo.load_turns(previous) == ()
        assert [note.text for note in repo.list_notes()] == ["概率复习笔记"]
        assert repo.delete_note("note")
        assert not repo.list_notes()
        with sqlite3.connect(tmp_path / "history.sqlite3") as raw:
            assert raw.execute("PRAGMA user_version").fetchone() == (1,)
            assert raw.execute("SELECT count(*) FROM question_search").fetchone() == (0,)
            assert raw.execute("SELECT count(*) FROM question_turns").fetchone() == (0,)
    finally:
        repo.close()


def test_feeding_badge_tracks_current_conversation_and_existing_note(tmp_path):
    now = datetime(2026, 12, 2, tzinfo=UTC)
    screenshot, _ = _legacy_history(tmp_path, now)
    repo = SqliteHistoryRepository(tmp_path, clock=lambda: now)
    try:
        assert not repo.list_screenshots()[0].fed
        repo.save_turn(screenshot, QuestionTurn("条件概率", "首轮内容"))
        turns = repo.load_turns(screenshot)
        digest = note_source_digest(screenshot, note_text(turns))
        assert not repo.list_screenshots()[0].fed
        repo.save_note("note1", "知识笔记", digest)
        assert repo.list_screenshots(query="条件概率")[0].fed
        assert repo.has_note(digest)
        repo.save_turn(screenshot, QuestionTurn("再问", "补充说明"))
        assert not repo.list_screenshots()[0].fed
        updated = note_source_digest(screenshot, note_text(repo.load_turns(screenshot)))
        assert updated != digest
        repo.save_note("note2", "新笔记", updated)
        assert repo.list_screenshots()[0].fed
        assert repo.delete_note("note2")
        assert not repo.list_screenshots()[0].fed
        assert len(repo.list_notes()) == 1
    finally:
        repo.close()


def test_long_conversation_retains_all_turns_and_bounds_only_service_payload(tmp_path):
    now = datetime(2026, 12, 2, tzinfo=UTC)
    screenshot, _ = _legacy_history(tmp_path, now)
    repo = SqliteHistoryRepository(tmp_path, clock=lambda: now)
    try:
        turns = tuple(
            QuestionTurn(f"提问编号 {i}", f"第{i}轮回答结论" + "具体说明" * 400)
            for i in range(1, 151)
        )
        for turn in turns:
            repo.save_turn(screenshot, turn)
        stored = repo.load_turns(screenshot)
        assert stored == turns
        assert repo.list_screenshots()[0].turn_count == 150
        assert repo.list_screenshots(query="第1轮回答结论")[0].id == screenshot
        assert repo.list_screenshots(query="第150轮回答结论")[0].id == screenshot
        request = follow_up_text("首轮截图文本" * 900, stored, "最新追问" * 160)
        note = note_text(stored)
        for payload in (request, note):
            assert len(payload) <= 4000
            assert "第150轮回答结论" in payload
            assert "因服务长度限制未发送" in payload
        assert "最新追问" * 160 in request
        assert "首轮截图文本" in request
    finally:
        repo.close()


def test_migration_failure_rolls_back_and_keeps_images(tmp_path):
    now = datetime.now(UTC)
    screenshot_id, png = _legacy_history(tmp_path, now, fail_migration=True)
    original = png.read_bytes()
    with pytest.raises(sqlite3.DatabaseError):
        SqliteHistoryRepository(tmp_path)
    assert png.read_bytes() == original
    with sqlite3.connect(tmp_path / "history.sqlite3") as raw:
        assert raw.execute("PRAGMA user_version").fetchone() == (0,)
        assert raw.execute("SELECT id FROM screenshots").fetchone() == (screenshot_id.value,)
        assert (
            raw.execute(
                "SELECT name FROM sqlite_schema WHERE name IN ('question_turns', 'question_search')"
            ).fetchall()
            == []
        )


@pytest.mark.parametrize("damaged", [b"", b"synthetic broken SQLite header"])
def test_corrupt_database_never_recovers_away_originals(tmp_path, damaged):
    _, png = _legacy_history(tmp_path, datetime.now(UTC))
    original = png.read_bytes()
    path = tmp_path / "history.sqlite3"
    path.write_bytes(damaged)
    with pytest.raises(sqlite3.DatabaseError):
        SqliteHistoryRepository(tmp_path)
    assert path.read_bytes() == damaged
    assert png.read_bytes() == original
