"""The deployed three-category animation schedule and pixel outfit template."""

import json
import random
import shutil
from pathlib import Path
from time import monotonic

from kanshan_pet.domain.shuffle_bag import ShuffleBag
from kanshan_pet.domain.task import TaskState
from kanshan_pet.infrastructure.preferences import PreferenceStore
from kanshan_pet.refresh_animation_assets import refresh
from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST, load_classic_catalog
from kanshan_pet.ui.animation_player import AnimationPlayer
from kanshan_pet.ui.outfit_catalog_loader import OutfitCatalogLoader
from kanshan_pet.ui.pet_window import PetWindow
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QSignalSpy, QTest
from tests.test_pet_window import StatefulController


def test_shuffle_bag_draws_every_action_once_and_avoids_adjacent_repeats():
    bag = ShuffleBag(random.Random(41))
    selections = [bag.draw(7) for _ in range(70)]
    for start in range(0, 70, 7):
        assert set(selections[start : start + 7]) == set(range(7))
    assert all(a != b for a, b in zip(selections, selections[1:], strict=False))
    assert bag.draw(1) == bag.draw(1) == 0


def test_pixel_template_is_discoverable_but_never_activated_before_replacement(qt_app, tmp_path):
    root = DEFAULT_MANIFEST.parent
    choices = OutfitCatalogLoader(root).discover()
    assert [(choice.outfit_id, choice.available) for choice in choices] == [
        ("classic", True),
        ("pixel", False),
    ]
    assert choices[1].display_name == "像素看山"
    assert "素材待替换" in choices[1].reason
    classic = {path.name for path in (root / "animations").glob("*.gif")}
    pixel = root / "outfits/pixel"
    names = {path.name for path in (pixel / "animations").glob("*.gif")}
    assert names == classic and len(names) == 20
    assert all(path.stat().st_size == 0 for path in (pixel / "animations").glob("*.gif"))
    pet = PetWindow(preference_store=PreferenceStore(tmp_path / "prefs.json"))
    try:
        before = pet._player.active_movie
        assert not pet.switch_outfit("pixel")
        assert pet.active_outfit_id == "classic"
        assert pet._player.active_movie is before
    finally:
        pet.close()


def test_pixel_refresh_skips_empty_template_then_calibrates_complete_pack(qt_app, tmp_path):
    root = DEFAULT_MANIFEST.parent
    copy = tmp_path / "kanshan"
    shutil.copytree(root / "outfits/pixel", copy / "outfits/pixel")
    shutil.copyfile(root / "manifest.json", copy / "manifest.json")
    shutil.copytree(root / "animations", copy / "animations")
    template = copy / "outfits/pixel/manifest.json"
    old = template.read_bytes()
    assert "素材待替换" in refresh(copy, "pixel")[0]
    assert template.read_bytes() == old
    for path in (template.parent / "animations").glob("*.gif"):
        shutil.copyfile(root / "animations" / path.name, path)
    entries = json.loads(old)
    entries["animations"]["idle"]["source_box"] = [0, 0, 1, 1]
    template.write_text(json.dumps(entries), encoding="utf-8")
    assert len(refresh(copy, "pixel")) == 20
    assert OutfitCatalogLoader(copy).load("pixel").animations["idle"].source_box.width() > 1
    assert all(
        path.read_bytes() == (root / "animations" / path.name).read_bytes()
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
        assert 25000 <= pet._idle_action_timer.interval() <= 50000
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
        assert len(set(seen[:4])) == len(set(seen[4:])) == 4
        assert all(a != b for a, b in zip(seen, seen[1:], strict=False))
    finally:
        pet.close()
