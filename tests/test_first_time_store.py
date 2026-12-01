from pathlib import Path

from kanshan_pet.infrastructure.first_time_store import FirstTimeStore


def test_missing_marker_and_unrelated_history_do_not_complete(tmp_path: Path):
    (tmp_path / "history.sqlite").write_text("old history", encoding="utf-8")
    path = tmp_path / "first_time.ini"
    assert not FirstTimeStore(path).is_completed()
    assert not path.exists()


def test_completion_survives_new_instances(tmp_path: Path):
    path = tmp_path / "first_time.ini"
    assert FirstTimeStore(path).mark_completed()
    assert FirstTimeStore(path).is_completed()
    assert FirstTimeStore(path).is_completed()
    assert "completed=1" in path.read_text(encoding="utf-8")


def test_invalid_marker_preserves_file(tmp_path: Path):
    path = tmp_path / "first_time.ini"
    original = "[first_time]\nv1\\completed=invalid\n"
    path.write_text(original, encoding="utf-8")
    store = FirstTimeStore(path)
    assert not store.is_completed()
    assert not store.mark_completed()
    assert path.read_text(encoding="utf-8") == original


def test_unwritable_parent_does_not_claim_success(tmp_path: Path):
    (tmp_path / "parent_file").write_text("x", encoding="utf-8")
    store = FirstTimeStore(tmp_path / "parent_file" / "first_time.ini")
    assert not store.mark_completed()
    assert not store.is_completed()


def test_marker_contains_no_private_data(tmp_path: Path):
    path = tmp_path / "first_time.ini"
    assert FirstTimeStore(path).mark_completed()
    content = path.read_text(encoding="utf-8")
    assert "completed=1" in content
    assert "history" not in content
    assert "screenshot" not in content
