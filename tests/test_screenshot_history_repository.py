import threading
from datetime import UTC, datetime, timedelta

import pytest
from kanshan_pet.domain.history import ScreenshotId
from kanshan_pet.infrastructure.history.sqlite_history_repository import (
    SqliteHistoryRepository,
)
from PySide6.QtGui import QColor, QImage


def image(color: str = "#ff335577") -> QImage:
    result = QImage(7, 5, QImage.Format.Format_ARGB32)
    result.fill(QColor(color))
    return result


def test_saves_lossless_png_and_lists_newest_first(tmp_path) -> None:
    now = datetime(2026, 5, 1, tzinfo=UTC)
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: now)
    first = repository.save_screenshot(image(), now - timedelta(minutes=1))
    second = repository.save_screenshot(image("#ff123456"), now)

    entries = repository.list_screenshots()

    assert [entry.id for entry in entries] == [second, first]
    loaded = repository.load_original(first)
    assert loaded is not None
    assert loaded.size() == image().size()
    assert loaded.pixelColor(0, 0) == image().pixelColor(0, 0)
    assert (tmp_path / entries[1].relative_path).suffix == ".png"
    repository.close()


def test_prunes_records_older_than_90_days_and_keeps_boundary(tmp_path) -> None:
    now = datetime(2026, 5, 1, tzinfo=UTC)
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: now)
    expired = repository.save_screenshot(image(), now - timedelta(days=90, seconds=1))
    boundary = repository.save_screenshot(image(), now - timedelta(days=90))

    entries = repository.list_screenshots()

    assert [entry.id for entry in entries] == [boundary]
    assert repository.load_original(expired) is None
    repository.close()


def test_deletes_only_requested_record_and_original(tmp_path) -> None:
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC))
    first = repository.save_screenshot(image())
    second = repository.save_screenshot(image())
    first_file = tmp_path / next(
        entry.relative_path for entry in repository.list_screenshots() if entry.id == first
    )

    assert repository.delete_screenshot(first) is True
    assert repository.delete_screenshot(first) is False
    assert not first_file.exists()
    assert [entry.id for entry in repository.list_screenshots()] == [second]
    repository.close()


def test_missing_or_corrupt_original_is_not_listed_as_usable(tmp_path) -> None:
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC))
    missing = repository.save_screenshot(image())
    item = repository.list_screenshots()[0]
    (tmp_path / item.relative_path).unlink()
    assert repository.load_original(missing) is None
    assert [entry.id for entry in repository.list_screenshots()] == [missing]
    corrupt = repository.save_screenshot(image())
    corrupt_item = next(entry for entry in repository.list_screenshots() if entry.id == corrupt)
    (tmp_path / corrupt_item.relative_path).write_bytes(b"not a PNG image")
    assert repository.load_original(corrupt) is None
    assert {entry.id for entry in repository.list_screenshots()} == {missing, corrupt}
    repository.close()


def test_unknown_id_does_not_delete_any_record(tmp_path) -> None:
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC))
    saved = repository.save_screenshot(image())
    assert repository.delete_screenshot(ScreenshotId("unknown")) is False
    assert [entry.id for entry in repository.list_screenshots()] == [saved]
    repository.close()


def test_delete_database_failure_restores_original_file(tmp_path) -> None:
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC))
    saved = repository.save_screenshot(image())
    item = repository.list_screenshots()[0]
    original = tmp_path / item.relative_path
    repository._connection.execute(
        "CREATE TRIGGER reject_screenshot_delete BEFORE DELETE ON screenshots "
        "BEGIN SELECT RAISE(ABORT, 'injected delete failure'); END"
    )
    repository._connection.commit()

    with pytest.raises(Exception, match="injected delete failure"):
        repository.delete_screenshot(saved)

    assert original.is_file()
    assert repository.load_original(saved) is not None
    repository.close()


def test_startup_restores_delete_tombstone_when_record_still_exists(tmp_path) -> None:
    now = datetime(2026, 5, 1, tzinfo=UTC)
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: now)
    saved = repository.save_screenshot(image())
    item = repository.list_screenshots()[0]
    original = tmp_path / item.relative_path
    tombstone = original.with_suffix(".delete")
    original.rename(tombstone)
    repository.close()

    recovered = SqliteHistoryRepository(tmp_path, clock=lambda: now)

    assert original.is_file()
    assert not tombstone.exists()
    assert recovered.load_original(saved) is not None
    recovered.close()


def test_repository_rejects_access_from_non_owner_thread(tmp_path) -> None:
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC))
    errors = []
    thread = threading.Thread(target=lambda: _capture_error(errors, repository.list_screenshots))
    thread.start()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert isinstance(errors[0], RuntimeError)
    repository.close()


def _capture_error(errors, operation):
    try:
        operation()
    except Exception as exc:
        errors.append(exc)


def test_generated_id_collision_never_overwrites_existing_original(tmp_path, monkeypatch):
    from kanshan_pet.infrastructure.history import sqlite_history_repository as module

    repository = SqliteHistoryRepository(tmp_path, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC))
    first_id = repository.save_screenshot(image())
    original = tmp_path / repository.list_screenshots()[0].relative_path
    fake_id = type("Id", (), {"hex": first_id.value})()
    monkeypatch.setattr(module.uuid, "uuid4", lambda: fake_id)

    with pytest.raises(FileExistsError):
        repository.save_screenshot(image("#ff000000"))

    assert original.is_file()
    assert repository.load_original(first_id).pixelColor(0, 0) == image().pixelColor(0, 0)
    assert len(repository.list_screenshots()) == 1
    repository.close()


def test_startup_removes_unreferenced_png_and_temporary_files(tmp_path):
    SqliteHistoryRepository(tmp_path).close()
    screenshots = tmp_path / "screenshots"
    orphan = screenshots / ("a" * 32 + ".png")
    temporary = screenshots / ("b" * 32 + ".tmp")
    orphan.write_bytes(b"orphan")
    temporary.write_bytes(b"partial")

    repository = SqliteHistoryRepository(tmp_path, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC))

    assert not orphan.exists()
    assert not temporary.exists()
    repository.close()


def test_startup_prunes_records_past_90_day_retention(tmp_path):
    first_day = datetime(2026, 1, 1, tzinfo=UTC)
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: first_day)
    expired_id = repository.save_screenshot(image())
    expired_file = tmp_path / repository.list_screenshots()[0].relative_path
    repository.close()

    reopened = SqliteHistoryRepository(
        tmp_path, clock=lambda: first_day + timedelta(days=90, seconds=1)
    )

    assert reopened.load_original(expired_id) is None
    assert not expired_file.exists()
    assert reopened.list_screenshots() == ()
    reopened.close()


def test_database_insert_failure_removes_new_png(tmp_path):
    repository = SqliteHistoryRepository(tmp_path, clock=lambda: datetime(2026, 5, 1, tzinfo=UTC))
    repository._connection.execute(
        "CREATE TRIGGER reject_screenshot_insert BEFORE INSERT ON screenshots "
        "BEGIN SELECT RAISE(ABORT, 'injected insert failure'); END"
    )
    repository._connection.commit()

    with pytest.raises(Exception, match="injected insert failure"):
        repository.save_screenshot(image())

    assert list((tmp_path / "screenshots").iterdir()) == []
    assert repository.list_screenshots() == ()
    repository.close()


def test_screenshot_directory_permission_failure_is_not_hidden(tmp_path, monkeypatch):
    from pathlib import Path

    original_mkdir = Path.mkdir

    def fail_screenshot_directory(path, *args, **kwargs):
        if path == tmp_path / "screenshots":
            raise PermissionError("injected storage permission failure")
        return original_mkdir(path, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", fail_screenshot_directory)

    with pytest.raises(PermissionError, match="injected storage permission failure"):
        SqliteHistoryRepository(tmp_path)


def test_delete_all_covers_unlisted_and_missing_images_and_preserves_notes(tmp_path):
    from kanshan_pet.domain.history import QuestionTurn

    repo = SqliteHistoryRepository(tmp_path)
    try:
        ids = [repo.save_screenshot(image()) for _ in range(105)]
        repo.save_turn(ids[0], QuestionTurn("合成问题", "合成回答"))
        repo.save_note("note", "独立合成笔记", "digest")
        directory = tmp_path / "screenshots"
        unrelated = directory / "unrelated.png"
        unrelated.write_bytes(b"unrelated")
        (directory / f"{ids[1].value}.png").unlink()
        assert len(repo.list_screenshots()) == 100
        assert len(repo.list_screenshots(query="合成问题")) == 1
        assert repo.delete_all_screenshots() == 105
        assert repo.list_screenshots() == repo.list_screenshots(query="合成问题") == ()
        assert repo.load_turns(ids[0]) == ()
        assert repo._connection.execute("SELECT count(*) FROM question_search").fetchone() == (0,)
        assert tuple(directory.iterdir()) == (unrelated,)
        assert repo.list_notes()[0].text == "独立合成笔记"
        assert repo.delete_all_screenshots() == 0
        assert repo.load_original(repo.save_screenshot(image())) is not None
    finally:
        repo.close()


def test_delete_all_database_failure_restores_every_original(tmp_path):
    repo = SqliteHistoryRepository(tmp_path)
    try:
        ids = [repo.save_screenshot(image()) for _ in range(3)]
        repo._connection.execute(
            "CREATE TRIGGER reject_bulk BEFORE DELETE ON screenshots "
            f"WHEN OLD.id = '{ids[1].value}' "
            "BEGIN SELECT RAISE(ABORT, 'injected bulk failure'); END"
        )
        repo._connection.commit()
        with pytest.raises(Exception, match="injected bulk failure"):
            repo.delete_all_screenshots()
        assert {item.id for item in repo.list_screenshots()} == set(ids)
        assert all(repo.load_original(key) is not None for key in ids)
        assert not list((tmp_path / "screenshots").glob("*.delete"))
    finally:
        repo.close()


def test_delete_all_rename_failure_restores_previously_staged_images(tmp_path, monkeypatch):
    import os

    repo = SqliteHistoryRepository(tmp_path)
    try:
        ids = [repo.save_screenshot(image()) for _ in range(3)]
        original_replace = os.replace
        staged = []

        def replace(source, destination):
            if destination.suffix == ".delete":
                staged.append(source)
                if len(staged) == 2:
                    raise OSError("injected file failure")
            return original_replace(source, destination)

        monkeypatch.setattr(os, "replace", replace)
        with pytest.raises(OSError, match="injected file failure"):
            repo.delete_all_screenshots()
        assert len(staged) == 2
        assert {item.id for item in repo.list_screenshots()} == set(ids)
        assert all(repo.load_original(key) is not None for key in ids)
        assert not list((tmp_path / "screenshots").glob("*.delete"))
    finally:
        repo.close()


def test_delete_all_cleanup_failure_keeps_recovery_file_until_reopen(tmp_path, monkeypatch):
    from pathlib import Path

    repo = SqliteHistoryRepository(tmp_path)
    try:
        key = repo.save_screenshot(image())
        repo.save_screenshot(image())
        repo.save_note("note", "独立笔记", "digest")
        leftover = tmp_path / "screenshots" / f"{key.value}.delete"
        unlink = Path.unlink

        def fail_once(path, *args, **kwargs):
            if path == leftover:
                raise PermissionError("injected cleanup failure")
            return unlink(path, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(Path, "unlink", fail_once)
            with pytest.raises(OSError, match="image cleanup failed"):
                repo.delete_all_screenshots()
        assert repo.list_screenshots() == ()
        assert leftover.is_file()
        assert list((tmp_path / "screenshots").glob("*.delete")) == [leftover]
    finally:
        repo.close()
    reopened = SqliteHistoryRepository(tmp_path)
    try:
        assert reopened.list_screenshots() == ()
        assert not leftover.exists()
        assert reopened.list_notes()[0].text == "独立笔记"
    finally:
        reopened.close()
