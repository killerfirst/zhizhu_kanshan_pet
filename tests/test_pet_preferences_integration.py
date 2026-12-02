"""Preference choices survive restart without crossing outfit or task boundaries."""

import json
import shutil
from pathlib import Path
from uuid import uuid4

from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.preferences import PetPreferences, PreferenceStore
from kanshan_pet.ui.animation_catalog import load_catalog
from kanshan_pet.ui.outfit_catalog_loader import OutfitCatalogLoader
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from tests.test_outfit_discovery import add_outfit, make_character_root
from tests.test_pet_window import StatefulController


def make_root(tmp_path):
    root = make_character_root(tmp_path)
    classic = root / "manifest.json"
    classic_raw = json.loads(classic.read_text(encoding="utf-8"))
    classic_raw.update(variants={}, idle_actions=[], idle_action_interval_ms=0)
    classic.write_text(json.dumps(classic_raw), encoding="utf-8")
    folder = add_outfit(root, "winter")
    manifest = folder / "manifest.json"
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    for name in ("idle-a.gif", "idle-b.gif"):
        shutil.copyfile(folder / "animations" / "idle.gif", folder / "animations" / name)
    raw["variants"] = {
        "idle": [
            dict(raw["animations"]["idle"], file=name) for name in ("idle-a.gif", "idle-b.gif")
        ]
    }
    shutil.copyfile(folder / "animations" / "clicked.gif", folder / "animations" / "idle-act.gif")
    raw["idle_actions"] = [dict(raw["animations"]["clicked"], file="idle-act.gif")]
    raw["idle_action_interval_ms"] = 1000
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    return root


def make_pet(qt_app, root, preference_path, monkeypatch, controller=None):
    import kanshan_pet.ui.pet_window as module

    monkeypatch.setattr(module, "load_catalog", lambda: load_catalog(root / "manifest.json"))
    monkeypatch.setattr(module, "OutfitCatalogLoader", lambda _root: OutfitCatalogLoader(root))
    pet = PetWindow(controller, preference_store=PreferenceStore(preference_path))
    pet.show()
    qt_app.processEvents()
    return pet


def current_file(pet):
    return Path(pet._player.active_movie.fileName()).name


def test_default_preferences_and_restart_restore_all_three_choices(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    path = tmp_path / "preferences.json"
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert (pet.active_outfit_id, pet.idle_variant, pet.idle_actions_enabled) == (
            "classic",
            0,
            True,
        )
        assert pet.switch_outfit("winter")
        assert pet.select_idle_variant(2)
        assert pet.set_idle_actions_enabled(False)
        assert current_file(pet) == "idle-b.gif"
    finally:
        pet.close()

    restarted = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert (
            restarted.active_outfit_id,
            restarted.idle_variant,
            restarted.idle_actions_enabled,
        ) == ("winter", 2, False)
        assert current_file(restarted) == "idle-b.gif"
        assert not restarted._idle_action_timer.isActive()
    finally:
        restarted.close()


def test_stale_outfit_and_variant_fall_back_without_rewriting(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    path = tmp_path / "preferences.json"
    PreferenceStore(path).save(PetPreferences("winter", 99, False))
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert pet.active_outfit_id == "winter"
        assert pet.idle_variant == 0
        assert current_file(pet) == "idle.gif"
        assert PreferenceStore(path).load().preferences.idle_variant == 99
    finally:
        pet.close()
    PreferenceStore(path).save(PetPreferences("missing", 1, False))
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert pet.active_outfit_id == "classic"
        assert pet.idle_variant == 0
        assert PreferenceStore(path).load().preferences.active_outfit == "missing"
    finally:
        pet.close()


def test_switch_resets_variant_and_failed_switch_keeps_it(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    path = tmp_path / "preferences.json"
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert pet.switch_outfit("winter")
        assert pet.select_idle_variant(1)
        assert not pet.switch_outfit("missing")
        assert (pet.active_outfit_id, pet.idle_variant) == ("winter", 1)
        assert pet.switch_outfit("classic")
        assert (pet.active_outfit_id, pet.idle_variant) == ("classic", 0)
        assert PreferenceStore(path).load().preferences == PetPreferences("classic", 0, True)
    finally:
        pet.close()


def test_disabled_idle_actions_stop_timer_and_enable_rearms(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    pet = make_pet(qt_app, root, tmp_path / "preferences.json", monkeypatch)
    try:
        assert pet.switch_outfit("winter")
        assert pet._idle_action_timer.isActive()
        assert pet.set_idle_actions_enabled(False)
        assert not pet._idle_action_timer.isActive()
        assert pet.set_idle_actions_enabled(True)
        assert pet._idle_action_timer.isActive()
        assert not pet.select_idle_variant(99)
        assert pet.idle_variant == 0
    finally:
        pet.close()
        assert not pet._idle_action_timer.isActive()


def test_idle_page_explains_missing_actions_and_applies_toggle(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    path = tmp_path / "preferences.json"
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        pet.open_main_window()
        pet._main_window._nav.button(3).click()
        qt_app.processEvents()
        picker = pet._main_window.idle_picker
        QTest.mouseClick(picker.actions_button, Qt.MouseButton.LeftButton)
        assert not pet.idle_actions_enabled
        assert not PreferenceStore(path).load().preferences.idle_actions_enabled
        assert not pet._idle_action_timer.isActive()
        assert "当前装扮没有待机小动作" in picker.actions_button.text()

        assert pet.switch_outfit("winter")
        pet.open_main_window()
        pet._main_window._nav.button(3).click()
        qt_app.processEvents()
        assert "已关闭" in picker.actions_button.text()
        assert "当前装扮没有待机小动作" not in picker.actions_button.text()
        QTest.mouseClick(picker.actions_button, Qt.MouseButton.LeftButton)
        assert "已开启" in picker.actions_button.text()
        assert PreferenceStore(path).load().preferences.idle_actions_enabled
        assert pet._idle_action_timer.isActive()
        QTest.mouseClick(picker.actions_button, Qt.MouseButton.LeftButton)
        assert not pet._idle_action_timer.isActive()
    finally:
        pet.close()


def test_selecting_idle_during_small_action_applies_immediately(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    pet = make_pet(qt_app, root, tmp_path / "preferences.json", monkeypatch)
    try:
        assert pet.switch_outfit("winter")
        pet._play_idle_action()
        assert pet._visual_state == "idle_action"
        assert pet.select_idle_variant(2)
        assert pet._visual_state == "idle"
        assert current_file(pet) == "idle-b.gif"
    finally:
        pet.close()


def test_task_animation_has_priority_over_idle_changes(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    controller = StatefulController()
    controller.state = TaskState.ASK_PENDING
    controller.task_id = uuid4()
    pet = make_pet(qt_app, root, tmp_path / "preferences.json", monkeypatch, controller)
    try:
        assert pet.switch_outfit("winter")
        pet._restore_task_animation()
        before = pet._player.active_movie
        task_id = controller.task_id
        assert pet.select_idle_variant(1)
        assert pet.set_idle_actions_enabled(False)
        assert pet._player.active_movie is before
        assert controller.task_id == task_id
        assert not pet._idle_action_timer.isActive()
        controller.state = TaskState.IDLE
        pet._restore_task_animation()
        assert current_file(pet) == "idle-a.gif"
    finally:
        pet.close()


def test_main_window_selection_saves_and_failed_write_keeps_session(qt_app, tmp_path, monkeypatch):
    import kanshan_pet.ui.pet_window as module

    root = make_root(tmp_path)
    path = tmp_path / "preferences.json"
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert pet.switch_outfit("winter")
        pet.open_main_window()
        pet._main_window._nav.button(3).click()
        qt_app.processEvents()
        assert pet._main_window.idle_picker.isVisible()
        assert list(pet._main_window.idle_picker.buttons) == [0, 1, 2]
        pet._main_window.idle_picker.buttons[1].click()
        assert pet.idle_variant == 1
        assert PreferenceStore(path).load().preferences.idle_variant == 1

        hints = []
        monkeypatch.setattr(module.QToolTip, "showText", lambda *_args: hints.append(_args[1]))
        monkeypatch.setattr(
            pet._preference_store,
            "save",
            lambda _value: (_ for _ in ()).throw(module.PreferenceSaveError("disk full")),
        )
        assert pet.set_idle_actions_enabled(False)
        assert not pet.idle_actions_enabled
        assert "未保存" in hints[-1]
        assert PreferenceStore(path).load().preferences.idle_actions_enabled
    finally:
        pet.close()


def test_corrupt_preferences_warn_and_are_preserved_until_user_change(
    qt_app, tmp_path, monkeypatch
):
    import kanshan_pet.ui.pet_window as module

    root = make_root(tmp_path)
    path = tmp_path / "preferences.json"
    path.write_bytes(b"{broken")
    hints = []
    monkeypatch.setattr(module.QToolTip, "showText", lambda *_args: hints.append(_args[1]))
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert pet.active_outfit_id == "classic"
        assert path.read_bytes() == b"{broken"
        assert any("偏好" in hint and "回退" in hint for hint in hints)
        assert pet.switch_outfit("winter")
        assert PreferenceStore(path).load().preferences.active_outfit == "winter"
        assert list(tmp_path.glob("preferences.json.corrupt-*"))[0].read_bytes() == b"{broken"
    finally:
        pet.close()


def test_removed_variant_falls_back_to_base_on_restart(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    path = tmp_path / "preferences.json"
    PreferenceStore(path).save(PetPreferences("winter", 2, True))
    manifest = root / "outfits" / "winter" / "manifest.json"
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    raw["variants"]["idle"].pop()
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert pet.active_outfit_id == "winter"
        assert pet.idle_variant == 0
        assert current_file(pet) == "idle.gif"
        assert PreferenceStore(path).load().preferences.idle_variant == 2
    finally:
        pet.close()


def test_missing_variant_file_rejects_outfit_and_uses_classic(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    path = tmp_path / "preferences.json"
    PreferenceStore(path).save(PetPreferences("winter", 2, True))
    (root / "outfits" / "winter" / "animations" / "idle-b.gif").unlink()
    pet = make_pet(qt_app, root, path, monkeypatch)
    try:
        assert pet.active_outfit_id == "classic"
        assert pet.idle_variant == 0
        assert current_file(pet) == "idle.gif"
        assert PreferenceStore(path).load().preferences.active_outfit == "winter"
    finally:
        pet.close()


def test_switch_refreshes_idle_page_and_close_releases_resources(qt_app, tmp_path, monkeypatch):
    root = make_root(tmp_path)
    pet = make_pet(qt_app, root, tmp_path / "preferences.json", monkeypatch)
    assert pet.switch_outfit("winter")
    pet.open_main_window()
    pet._main_window._nav.button(3).click()
    assert pet._main_window.idle_picker.isVisible()
    assert pet.switch_outfit("classic")
    assert list(pet._main_window.idle_picker.buttons) == [0]
    pet.close()
    assert not pet._main_window.isVisible()
    assert not pet._idle_action_timer.isActive()
    assert not pet._placeholder_timer.isActive()
    assert pet._player.active_movie is None


def test_terminal_reaction_is_not_replayed_by_idle_preference_changes(
    qt_app, tmp_path, monkeypatch
):
    root = make_root(tmp_path)
    controller = StatefulController()
    controller.state = TaskState.ANSWER_READY
    controller.task_id = uuid4()
    pet = make_pet(qt_app, root, tmp_path / "preferences.json", monkeypatch, controller)
    try:
        assert pet.switch_outfit("winter")
        pet._terminal_reaction_played = (str(controller.task_id), TaskState.ANSWER_READY)
        pet._visual_state = "answering"
        assert pet._visual_state == "answering"
        task_id = controller.task_id
        assert pet.select_idle_variant(1)
        assert pet.set_idle_actions_enabled(False)
        assert pet._visual_state == "answering"
        assert controller.task_id == task_id
        pet._on_animation_finished("answering")
        assert pet._visual_state == "idle"
        assert current_file(pet) == "idle-a.gif"
        pet._restore_task_animation()
        assert pet._visual_state == "idle"
        assert controller.task_id == task_id
    finally:
        pet.close()
