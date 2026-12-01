"""Local pet preferences are small, validated, and recoverable."""

import json

import pytest
from kanshan_pet.infrastructure.preferences import (
    PetPreferences,
    PreferenceSaveError,
    PreferenceStore,
)


def test_missing_preferences_use_defaults_without_creating_file(tmp_path):
    path = tmp_path / "preferences.json"
    result = PreferenceStore(path).load()
    assert result.status == "missing"
    assert result.preferences == PetPreferences()
    assert not path.exists()


def test_preferences_roundtrip_contains_only_public_fields(tmp_path):
    path = tmp_path / "preferences.json"
    expected = PetPreferences("winter", 2, False)
    PreferenceStore(path).save(expected)
    assert PreferenceStore(path).load().preferences == expected
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "schema_version": 1,
        "active_outfit": "winter",
        "idle_variant": 2,
        "idle_actions_enabled": False,
    }


@pytest.mark.parametrize(
    ("content", "status"),
    [
        (b"{oops", "corrupt"),
        (b"\xff", "corrupt"),
        (b"[]", "corrupt"),
        (b'{"schema_version": 1}', "corrupt"),
        (
            b'{"schema_version": 1, "active_outfit": "classic", '
            b'"idle_variant": 0, "idle_actions_enabled": true, "extra": 1}',
            "corrupt",
        ),
        (
            b'{"schema_version": 1, "active_outfit": "classic", '
            b'"idle_variant": -1, "idle_actions_enabled": true}',
            "corrupt",
        ),
        (
            b'{"schema_version": 1, "active_outfit": "classic", '
            b'"idle_variant": true, "idle_actions_enabled": true}',
            "corrupt",
        ),
        (
            b'{"schema_version": 9, "active_outfit": "classic", '
            b'"idle_variant": 0, "idle_actions_enabled": true}',
            "unsupported",
        ),
    ],
)
def test_untrusted_preferences_fall_back_without_rewriting(tmp_path, content, status):
    path = tmp_path / "preferences.json"
    path.write_bytes(content)
    result = PreferenceStore(path).load()
    assert result.status == status
    assert result.preferences == PetPreferences()
    assert path.read_bytes() == content


def test_explicit_save_preserves_a_corrupt_original(tmp_path):
    path = tmp_path / "preferences.json"
    path.write_bytes(b"{broken")
    store = PreferenceStore(path)
    assert store.load().status == "corrupt"
    store.save(PetPreferences("winter", 1, False))
    assert PreferenceStore(path).load().preferences == PetPreferences("winter", 1, False)
    backups = list(tmp_path.glob("preferences.json.corrupt-*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == b"{broken"


def test_newer_version_is_not_overwritten(tmp_path):
    path = tmp_path / "preferences.json"
    original = b'{"schema_version": 9}'
    path.write_bytes(original)
    with pytest.raises(PreferenceSaveError):
        PreferenceStore(path).save(PetPreferences())
    assert path.read_bytes() == original


def test_unreadable_directory_is_not_overwritten(tmp_path):
    path = tmp_path / "preferences.json"
    path.mkdir()
    store = PreferenceStore(path)
    assert store.load().status == "unreadable"
    with pytest.raises(PreferenceSaveError):
        store.save(PetPreferences())
    assert path.is_dir()


@pytest.mark.parametrize(
    "preferences",
    [
        PetPreferences("", 0, True),
        PetPreferences("classic", True, True),
        PetPreferences("classic", -1, True),
        PetPreferences("classic", 0, 1),
    ],
)
def test_invalid_save_does_not_create_file(tmp_path, preferences):
    path = tmp_path / "preferences.json"
    with pytest.raises(PreferenceSaveError):
        PreferenceStore(path).save(preferences)
    assert not path.exists()


def test_failed_replace_keeps_existing_file_and_cleans_temp(tmp_path, monkeypatch):
    import kanshan_pet.infrastructure.preferences as module

    path = tmp_path / "preferences.json"
    store = PreferenceStore(path)
    store.save(PetPreferences())
    original = path.read_bytes()

    def denied(*_args):
        raise PermissionError("locked")

    monkeypatch.setattr(module.os, "replace", denied)
    with pytest.raises(PreferenceSaveError):
        store.save(PetPreferences("winter", 1, False))
    assert path.read_bytes() == original
    assert not list(tmp_path.glob("*.tmp"))


def test_backup_failure_refuses_to_overwrite_corrupt_file(tmp_path, monkeypatch):
    import kanshan_pet.infrastructure.preferences as module

    path = tmp_path / "preferences.json"
    path.write_bytes(b"{broken")

    def denied(*_args):
        raise PermissionError("backup denied")

    monkeypatch.setattr(module.shutil, "copyfileobj", denied)
    with pytest.raises(PreferenceSaveError):
        PreferenceStore(path).save(PetPreferences("winter", 1, False))
    assert path.read_bytes() == b"{broken"
    assert not list(tmp_path.glob("preferences.json.corrupt-*"))


def test_external_corruption_after_load_is_preserved_on_save(tmp_path):
    path = tmp_path / "preferences.json"
    store = PreferenceStore(path)
    store.save(PetPreferences())
    assert store.load().status == "ok"
    path.write_bytes(b"{new corruption")
    store.save(PetPreferences("winter", 1, False))
    assert list(tmp_path.glob("preferences.json.corrupt-*"))[0].read_bytes() == b"{new corruption"
