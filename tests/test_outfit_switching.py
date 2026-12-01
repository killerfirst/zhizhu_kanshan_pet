"""Switching outfits preserves the running pet and task."""

from pathlib import Path
from uuid import uuid4

from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.preferences import PreferenceStore
from kanshan_pet.ui.animation_catalog import load_catalog
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QPoint
from tests.test_outfit_discovery import add_outfit, make_character_root
from tests.test_pet_window import StatefulController


def make_pet(qt_app, tmp_path, monkeypatch, app=None):
    import kanshan_pet.ui.pet_window as module
    from kanshan_pet.ui.outfit_catalog_loader import OutfitCatalogLoader

    root = make_character_root(tmp_path)
    add_outfit(root, "winter")
    monkeypatch.setattr(module, "load_catalog", lambda: load_catalog(root / "manifest.json"))
    monkeypatch.setattr(module, "OutfitCatalogLoader", lambda _root: OutfitCatalogLoader(root))
    pet = PetWindow(app, preference_store=PreferenceStore(tmp_path / "preferences.json"))
    pet.show()
    qt_app.processEvents()
    return pet, root


def test_switch_changes_all_animation_paths_and_keeps_geometry(qt_app, tmp_path, monkeypatch):
    pet, root = make_pet(qt_app, tmp_path, monkeypatch)
    try:
        pet.move(QPoint(220, 160))
        before = pet.geometry()
        assert pet.active_outfit_id == "classic"
        assert pet.switch_outfit("winter")
        qt_app.processEvents()
        assert pet.active_outfit_id == "winter"
        assert pet.geometry() == before
        assert pet._player.active_movie is not None
        assert all(str(root / "outfits" / "winter") in path for path in pet._player._movies)
        pet._play_state("reading")
        assert pet._player.active_name == "idle"
        assert all(str(root / "outfits" / "winter") in path for path in pet._player._movies)
        assert pet.switch_outfit("classic")
        assert pet.active_outfit_id == "classic"
    finally:
        pet.close()


def test_bad_target_keeps_old_outfit_and_current_question(qt_app, tmp_path, monkeypatch):
    app = StatefulController()
    app.state = TaskState.ASK_PENDING
    app.task_id = uuid4()
    pet, root = make_pet(qt_app, tmp_path, monkeypatch, app)
    try:
        pet._restore_task_animation()
        old_movie = pet._player.active_movie
        old_geometry = pet.geometry()
        (root / "outfits" / "winter" / "animations" / "idle.gif").unlink()
        assert not pet.switch_outfit("winter")
        assert pet.active_outfit_id == "classic"
        assert pet._player.active_movie is old_movie
        assert pet.geometry() == old_geometry
        assert app.state == TaskState.ASK_PENDING
        assert app.task_id is not None
    finally:
        pet.close()


def test_switch_while_question_waits_replays_new_outfit_thinking(qt_app, tmp_path, monkeypatch):
    app = StatefulController()
    app.state = TaskState.ASK_PENDING
    app.task_id = uuid4()
    pet, root = make_pet(qt_app, tmp_path, monkeypatch, app)
    try:
        assert pet.switch_outfit("winter")
        assert pet._player.active_name == "idle"
        assert pet._player.active_movie is not None
        assert Path(pet._player.active_movie.fileName()).is_relative_to(root / "outfits" / "winter")
        assert app.task_id is not None
    finally:
        pet.close()


def test_failed_playback_restores_old_outfit(qt_app, tmp_path, monkeypatch):
    pet, _root = make_pet(qt_app, tmp_path, monkeypatch)
    real_play = pet._player.play

    def fail_winter(name, spec):
        if "winter" in spec.path.parts:
            return False
        return real_play(name, spec)

    monkeypatch.setattr(pet._player, "play", fail_winter)
    try:
        assert not pet.switch_outfit("winter")
        assert pet.active_outfit_id == "classic"
        assert pet._player.active_movie is not None
    finally:
        pet.close()


def test_failed_playback_from_placeholder_remains_interactive(qt_app, tmp_path, monkeypatch):
    pet, _root = make_pet(qt_app, tmp_path, monkeypatch)
    pet._player.clear()
    pet._catalog = None
    monkeypatch.setattr(pet._player, "play", lambda _name, _spec: False)
    try:
        assert not pet.switch_outfit("winter")
        assert pet._catalog is None
        assert pet.isVisible()
    finally:
        pet.close()


def test_failed_switch_keeps_existing_short_answer_visible(qt_app, tmp_path, monkeypatch):
    pet, _root = make_pet(qt_app, tmp_path, monkeypatch)
    try:
        pet.show_message("已得到的简短回答", kind="answer")
        assert pet._bubble.message_kind == "answer"
        assert not pet.switch_outfit("missing")
        assert pet._bubble.message_kind == "answer"
        assert "已得到的简短回答" in "".join(pet._bubble._pages)
    finally:
        pet.close()
