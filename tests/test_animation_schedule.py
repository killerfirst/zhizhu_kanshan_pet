"""The deployed three-category animation schedule and pixel outfit."""

import json
import random
import shutil
from pathlib import Path
from time import monotonic

from kanshan_pet.domain.shuffle_bag import ShuffleBag
from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.preferences import PreferenceStore
from kanshan_pet.refresh_animation_assets import refresh
from kanshan_pet.refresh_feeding_assets import measure_gif
from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST, load_classic_catalog
from kanshan_pet.ui.animation_player import AnimationPlayer
from kanshan_pet.ui.outfit_catalog_loader import OutfitCatalogLoader
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QSignalSpy, QTest
from tests.test_pet_window import StatefulController


def test_shuffle_bag_draws_every_action_once_and_avoids_adjacent_repeats():
    bag = ShuffleBag(random.Random(41))
    selections = [bag.draw(7) for _ in range(70)]
    for start in range(0, 70, 7):
        assert set(selections[start : start + 7]) == set(range(7))
    assert all(a != b for a, b in zip(selections, selections[1:], strict=False))
    assert bag.draw(1) == bag.draw(1) == 0


def test_pixel_outfit_is_complete_calibrated_and_switchable(qt_app, tmp_path):
    root = DEFAULT_MANIFEST.parent
    loader = OutfitCatalogLoader(root)
    choices = loader.discover()
    assert [(choice.outfit_id, choice.available) for choice in choices] == [
        ("classic", True),
        ("pixel", True),
        ("pixel-christmas", True),
        ("pixel-office", True),
    ]
    assert choices[1].display_name == "像素看山"
    assert not choices[1].reason
    pixel = root / "outfits/pixel"
    catalog = loader.load("pixel")
    classic = loader.load("classic")
    assert catalog.display_size == classic.display_size == 128
    assert catalog.animations.keys() == classic.animations.keys()
    assert len(catalog.variants["clicked"]) == 6
    assert len(catalog.idle_actions) == 4
    assert catalog.idle_action_interval_ms == classic.idle_action_interval_ms == 10_000
    specs = [*catalog.animations.values(), *catalog.variants["clicked"], *catalog.idle_actions]
    classic_specs = [
        *classic.animations.values(),
        *classic.variants["clicked"],
        *classic.idle_actions,
    ]
    assert len(specs) == 20
    assert {spec.path.name: spec.repeat for spec in specs} == {
        spec.path.name: spec.repeat for spec in classic_specs
    }
    assert {spec.path.name for spec in specs} == {
        path.name for path in (pixel / "animations").glob("*.gif")
    }
    for spec in specs:
        assert spec.path.is_relative_to(pixel / "animations")
        box, frames, duration = measure_gif(spec.path)
        assert spec.source_box == QRect(*box)
        assert frames > 1
        if not spec.repeat:
            assert duration <= spec.max_duration_ms
    store = PreferenceStore(tmp_path / "prefs.json")
    pet = PetWindow(preference_store=store)
    try:
        assert pet.switch_outfit("pixel")
        assert pet._idle_action_timer.interval() == 10_000
        assert pet.active_outfit_id == "pixel"
        assert Path(pet._player.active_movie.fileName()) == catalog.animations["idle"].path
        assert not pet._player.current_pixmap.isNull()
        assert pet.switch_outfit("classic")
        assert pet.active_outfit_id == "classic"
        assert pet.switch_outfit("pixel")
    finally:
        pet.close()
    assert store.load().preferences.active_outfit == "pixel"
    restored = PetWindow(preference_store=store)
    try:
        assert restored.active_outfit_id == "pixel"
        assert Path(restored._player.active_movie.fileName()) == catalog.animations["idle"].path
    finally:
        restored.close()


def test_pixel_refresh_skips_incomplete_pack_then_calibrates_complete_pack(qt_app, tmp_path):
    root = DEFAULT_MANIFEST.parent
    copy = tmp_path / "kanshan"
    shutil.copytree(root / "outfits/pixel", copy / "outfits/pixel")
    shutil.copyfile(root / "manifest.json", copy / "manifest.json")
    shutil.copytree(root / "animations", copy / "animations")
    template = copy / "outfits/pixel/manifest.json"
    old = template.read_bytes()
    # Simulate an unfinished replacement without changing the deployed outfit.
    (template.parent / "animations/idle.gif").write_bytes(b"")
    loader = OutfitCatalogLoader(copy)
    choices = loader.discover()
    assert [(choice.outfit_id, choice.available) for choice in choices] == [
        ("classic", True),
        ("pixel", False),
    ]
    assert choices[1].display_name == "像素看山"
    assert "素材待替换" in choices[1].reason
    pet = PetWindow(preference_store=PreferenceStore(tmp_path / "prefs.json"))
    pet._outfit_loader = loader
    try:
        before = pet._player.active_movie
        assert not pet.switch_outfit("pixel")
        assert pet.active_outfit_id == "classic"
        assert pet._player.active_movie is before
    finally:
        pet.close()
    assert "素材待替换" in refresh(copy, "pixel")[0]
    assert template.read_bytes() == old
    source = root / "outfits/pixel/animations"
    shutil.copyfile(source / "idle.gif", template.parent / "animations/idle.gif")
    entries = json.loads(old)
    entries["animations"]["idle"]["source_box"] = [0, 0, 1, 1]
    template.write_text(json.dumps(entries), encoding="utf-8")
    assert len(refresh(copy, "pixel")) == 20
    assert OutfitCatalogLoader(copy).load("pixel").animations["idle"].source_box.width() > 1
    assert all(
        path.read_bytes() == (source / path.name).read_bytes()
        for path in (template.parent / "animations").glob("*.gif")
    )


def test_long_official_idle_action_finishes_on_last_frame(qt_app):
    catalog = load_classic_catalog()
    spec = next(spec for spec in catalog.idle_actions if spec.path.name == "idle_computer.gif")
    player = AnimationPlayer()
    done = QSignalSpy(player.finished)
    observed = []
    player.frame_ready.connect(lambda: observed.append(player.active_movie.currentFrameNumber()))
    started = monotonic()
    try:
        assert player.play("idle_action", spec)
        assert done.wait(10000)
        assert done.count() == 1
        assert monotonic() - started >= 5.5
        assert set(observed) == set(range(120))
        assert not player.is_playing
    finally:
        player.clear()


def test_ambient_random_schedule_and_task_preemption(qt_app, tmp_path):
    controller = StatefulController()
    pet = PetWindow(controller, preference_store=PreferenceStore(tmp_path / "prefs.json"))
    pet.show()
    try:
        assert pet._idle_action_timer.interval() == 10_000
        assert pet._idle_action_timer.isActive()
        seen = []
        for _ in range(8):
            pet._idle_action_timer.timeout.emit()
            assert pet._player.active_name == "idle_action"
            seen.append(Path(pet._player.active_movie.fileName()).name)
            assert not pet._idle_action_timer.isActive()
            # A real click interrupts this animation immediately, not after 3–6 seconds.
            mask = pet.mask()
            point = next(
                QPoint(x, y)
                for y in range(20, 110)
                for x in range(20, 110)
                if mask.contains(QPoint(x, y))
            )
            QTest.mouseClick(pet, Qt.MouseButton.LeftButton, pos=point)
            assert pet._player.active_name == "clicked"
            controller.begin_capture()
            assert pet._player.active_name == "idle"
            assert not pet._idle_action_timer.isActive()
            controller.change(TaskState.ASK_PENDING)
            assert pet._player.active_name == "thinking"
            pet._idle_action_timer.timeout.emit()
            assert pet._player.active_name == "thinking"
            controller.change(TaskState.CANCELLED)
            assert pet._player.active_name == "idle"
            assert pet._idle_action_timer.isActive()
            assert pet._idle_action_timer.interval() == 10_000
        assert len(set(seen[:4])) == len(set(seen[4:])) == 4
        assert all(a != b for a, b in zip(seen, seen[1:], strict=False))
    finally:
        pet.close()
