"""Contracts for the generated Kanshan GIF character pack."""

import json
import shutil
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtGui import QBitmap, QImageReader, QRegion
from PySide6.QtTest import QSignalSpy


def configured_pack(tmp_path: Path, *, variants=None, idle_actions=None, interval=0) -> Path:
    from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST

    source = DEFAULT_MANIFEST.parent
    target = tmp_path / "kanshan"
    (target / "animations").mkdir(parents=True)
    for name in ("idle.gif", "clicked.gif", "dragging.gif"):
        shutil.copyfile(source / "animations" / name, target / "animations" / name)
    raw = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
    raw["animations"] = {name: raw["animations"][name] for name in ("idle", "clicked", "dragging")}
    raw["variants"] = variants or {}
    raw["idle_actions"] = idle_actions or []
    raw["idle_action_interval_ms"] = interval
    manifest = target / "manifest.json"
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    return manifest


def test_default_character_pack_loads_ten_decodable_actions():
    from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST, load_classic_catalog

    catalog = load_classic_catalog(DEFAULT_MANIFEST)
    assert catalog.display_size == 128
    assert set(catalog.animations) == {
        "idle",
        "clicked",
        "dragging",
        "reading",
        "thinking",
        "answering",
        "error",
        "feeding_wait",
        "feeding_thinking",
        "feeding_celebrate",
    }
    assert catalog.animations["clicked"].repeat is False
    assert catalog.animations["idle"].repeat is True
    assert catalog.animations["dragging"].repeat is True
    assert catalog.animations["reading"].repeat is True
    assert catalog.animations["thinking"].repeat is True
    assert catalog.animations["answering"].repeat is False
    assert catalog.animations["error"].repeat is False
    assert catalog.animations["feeding_wait"].repeat is True
    assert catalog.animations["feeding_thinking"].repeat is True
    assert catalog.animations["feeding_celebrate"].repeat is False
    for spec in catalog.animations.values():
        reader = QImageReader(str(spec.path))
        assert reader.canRead()
        assert reader.imageCount() > 1
        assert spec.source_box.width() > 0
        assert spec.source_box.height() > 0
        assert reader.size().width() >= spec.source_box.right() + 1
        assert reader.size().height() >= spec.source_box.bottom() + 1


def test_every_gif_frame_fits_its_configured_visible_box(qt_app):
    from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST, load_classic_catalog

    catalog = load_classic_catalog(DEFAULT_MANIFEST)
    specs = [
        *catalog.animations.values(),
        *catalog.variants["clicked"],
        *catalog.idle_actions,
    ]
    assert len(specs) == 20
    for spec in specs:
        reader = QImageReader(str(spec.path))
        for _ in range(reader.imageCount()):
            image = reader.read()
            assert not image.isNull()
            visible = QRegion(QBitmap.fromImage(image.createAlphaMask())).boundingRect()
            assert spec.source_box.contains(visible), spec.path.name


def test_refresh_feeding_assets_updates_crop_without_touching_gif(qt_app, tmp_path):
    from kanshan_pet.refresh_feeding_assets import refresh
    from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST

    directory = tmp_path / "animations"
    directory.mkdir()
    source = DEFAULT_MANIFEST.parent / "animations" / "feeding_thinking.gif"
    target = directory / source.name
    shutil.copyfile(source, target)
    original = target.read_bytes()
    manifest = tmp_path / "feeding.json"
    manifest.write_text(
        json.dumps(
            {"feeding_thinking": {"file": target.name, "source_box": [0, 0, 1, 1], "repeat": True}}
        ),
        encoding="utf-8",
    )
    assert refresh(tmp_path)
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    assert raw["feeding_thinking"]["source_box"] != [0, 0, 1, 1]
    assert raw["feeding_thinking"]["repeat"] is True
    assert target.read_bytes() == original


def test_provided_task_gifs_have_transparent_corners_and_bounded_reactions(qt_app):
    from kanshan_pet.ui.animation_catalog import load_catalog

    catalog = load_catalog()
    expected = {
        "reading": (12, True),
        "thinking": (12, True),
        "answering": (12, False),
        "error": (12, False),
    }
    for name, (frame_count, repeat) in expected.items():
        spec = catalog.animations[name]
        reader = QImageReader(str(spec.path))
        assert reader.imageCount() == frame_count
        assert spec.repeat is repeat
        duration = 0
        for _ in range(frame_count):
            frame = reader.read()
            assert frame.pixelColor(0, 0).alpha() == 0
            assert frame.pixelColor(frame.width() - 1, frame.height() - 1).alpha() == 0
            duration += reader.nextImageDelay()
        if not repeat:
            assert duration <= spec.max_duration_ms <= 3000


@pytest.mark.parametrize("name", ["reading", "thinking"])
def test_provided_looping_task_gif_stays_active(qt_app, name):
    from kanshan_pet.ui.animation_catalog import load_catalog
    from kanshan_pet.ui.animation_player import AnimationPlayer

    player = AnimationPlayer()
    frames = QSignalSpy(player.frame_ready)
    assert player.play(name, load_catalog().animations[name])
    assert frames.wait(1000)
    assert player.active_name == name
    assert player.is_playing
    player.stop()


@pytest.mark.parametrize("name", ["answering", "error"])
def test_provided_terminal_task_gif_finishes_once(qt_app, name):
    from kanshan_pet.ui.animation_catalog import load_catalog
    from kanshan_pet.ui.animation_player import AnimationPlayer

    player = AnimationPlayer()
    finished = QSignalSpy(player.finished)
    assert player.play(name, load_catalog().animations[name])
    assert finished.wait(3000)
    assert finished.at(0)[0] == name
    assert not player.is_playing
    player.stop()


def test_catalog_rejects_missing_animation_file(tmp_path):
    from kanshan_pet.ui.animation_catalog import load_catalog

    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "display_size": 128,
                "animations": {
                    "idle": {"file": "missing.gif", "repeat": True, "source_box": [0, 0, 32, 32]},
                    "clicked": {
                        "file": "missing.gif",
                        "repeat": False,
                        "source_box": [0, 0, 32, 32],
                    },
                    "dragging": {
                        "file": "missing.gif",
                        "repeat": True,
                        "source_box": [0, 0, 32, 32],
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing.gif"):
        load_catalog(manifest)


def test_catalog_rejects_path_outside_character_pack(tmp_path):
    from kanshan_pet.ui.animation_catalog import load_catalog

    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "display_size": 128,
                "animations": {
                    key: {
                        "file": "../../secret.gif",
                        "repeat": key != "clicked",
                        "source_box": [0, 0, 32, 32],
                    }
                    for key in ("idle", "clicked", "dragging")
                },
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="animation path"):
        load_catalog(manifest)


def test_catalog_rejects_malformed_manifest_without_attribute_error(tmp_path):
    from kanshan_pet.ui.animation_catalog import load_catalog

    manifest = tmp_path / "manifest.json"
    manifest.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest"):
        load_catalog(manifest)


def test_catalog_rejects_malformed_animation_entry_without_attribute_error(tmp_path):
    from kanshan_pet.ui.animation_catalog import load_catalog

    manifest = configured_pack(tmp_path)
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    raw["animations"]["clicked"] = []
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="animation entry"):
        load_catalog(manifest)


def test_catalog_accepts_configured_variants_and_idle_actions(tmp_path):
    from kanshan_pet.ui.animation_catalog import load_catalog

    click_variant = {
        "file": "clicked.gif",
        "repeat": False,
        "source_box": [15, 103, 274, 414],
        "max_duration_ms": 1600,
    }
    idle_action = dict(click_variant)
    manifest = configured_pack(
        tmp_path,
        variants={"clicked": [click_variant]},
        idle_actions=[idle_action],
        interval=30,
    )
    catalog = load_catalog(manifest)
    assert len(catalog.variants["clicked"]) == 1
    assert len(catalog.idle_actions) == 1
    assert catalog.idle_action_interval_ms == 30


def test_catalog_rejects_looping_idle_action(tmp_path):
    from kanshan_pet.ui.animation_catalog import load_catalog

    manifest = configured_pack(
        tmp_path,
        idle_actions=[{"file": "idle.gif", "repeat": True, "source_box": [74, 54, 183, 261]}],
        interval=30,
    )
    with pytest.raises(ValueError, match="idle actions"):
        load_catalog(manifest)


@pytest.mark.parametrize(
    ("name", "repeat", "source"),
    [
        ("reading", True, "idle"),
        ("thinking", True, "dragging"),
        ("answering", False, "clicked"),
        ("error", False, "clicked"),
    ],
)
def test_catalog_accepts_each_optional_task_action(tmp_path, name, repeat, source):
    from kanshan_pet.ui.animation_catalog import load_catalog

    manifest = configured_pack(tmp_path)
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    raw["animations"][name] = {
        **raw["animations"][source],
        "repeat": repeat,
        "max_duration_ms": 1600 if not repeat else 0,
    }
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    catalog = load_catalog(manifest)
    assert catalog.animations[name].repeat is repeat
    assert len(catalog.animations) == 4


@pytest.mark.parametrize("name", ["unknown", "reading", "answering"])
def test_catalog_rejects_unknown_or_invalid_optional_action(tmp_path, name):
    from kanshan_pet.ui.animation_catalog import load_catalog

    manifest = configured_pack(tmp_path)
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    raw["animations"][name] = {
        **raw["animations"]["idle"],
        "repeat": name == "answering",
    }
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        load_catalog(manifest)


def test_catalog_rejects_optional_action_outside_pack(tmp_path):
    from kanshan_pet.ui.animation_catalog import load_catalog

    manifest = configured_pack(tmp_path)
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    raw["animations"]["reading"] = {
        **raw["animations"]["idle"],
        "file": "../idle.gif",
    }
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="animation path"):
        load_catalog(manifest)


def test_player_stops_infinite_loop_gif_after_one_clicked_cycle(qt_app):
    from kanshan_pet.ui.animation_catalog import load_catalog
    from kanshan_pet.ui.animation_player import AnimationPlayer

    player = AnimationPlayer()
    finished = QSignalSpy(player.finished)
    assert player.play("clicked", load_catalog().animations["clicked"])
    assert finished.wait(2000)
    assert finished.at(0)[0] == "clicked"
    assert not player.is_playing
    assert player.current_pixmap.isNull() is False
    player.stop()


def test_player_uses_visible_alpha_for_hit_region(qt_app):
    from kanshan_pet.ui.animation_catalog import load_catalog
    from kanshan_pet.ui.animation_player import AnimationPlayer

    player = AnimationPlayer()
    assert player.play("idle", load_catalog().animations["idle"])
    qt_app.processEvents()
    assert player.current_pixmap.size().width() == 128
    assert player.current_pixmap.size().height() == 128
    assert player.hit_region.contains(QPoint(64, 64))
    assert not player.hit_region.contains(QPoint(0, 0))
    player.stop()


@pytest.mark.parametrize("outfit_id", ["pixel-christmas", "pixel-office"])
def test_pixel_outfits_render_at_matching_visible_size(qt_app, outfit_id):
    from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST
    from kanshan_pet.ui.animation_player import AnimationPlayer
    from kanshan_pet.ui.outfit_catalog_loader import OutfitCatalogLoader

    loader = OutfitCatalogLoader(DEFAULT_MANIFEST.parent)

    def visible_boxes(catalog):
        player = AnimationPlayer(display_size=catalog.display_size)
        specs = [*catalog.animations.values(), *catalog.variants["clicked"], *catalog.idle_actions]
        boxes = {}
        try:
            for spec in specs:
                assert player.play(spec.path.name, spec)
                # play() renders frame zero synchronously; compare the same frame of each pack.
                assert not player.hit_region.isEmpty(), spec.path.name
                boxes[spec.path.name] = player.hit_region.boundingRect()
        finally:
            player.clear()
        return boxes

    reference = visible_boxes(loader.load("pixel"))
    actual = visible_boxes(loader.load(outfit_id))
    assert len(reference) == 20
    assert actual.keys() == reference.keys()
    for filename, box in reference.items():
        assert actual[filename] == box, filename


def test_player_switches_without_leaving_old_movie_running(qt_app):
    from kanshan_pet.ui.animation_catalog import load_catalog
    from kanshan_pet.ui.animation_player import AnimationPlayer

    catalog = load_catalog()
    player = AnimationPlayer()
    assert player.play("idle", catalog.animations["idle"])
    idle_movie = player.active_movie
    assert player.play("dragging", catalog.animations["dragging"])
    assert player.active_name == "dragging"
    assert idle_movie.state() == idle_movie.MovieState.NotRunning
    player.stop()
    assert not player.is_playing


def test_clear_releases_old_outfit_movies_and_all_frame_caches(qt_app):
    from kanshan_pet.ui.animation_catalog import load_catalog
    from kanshan_pet.ui.animation_player import AnimationPlayer

    catalog = load_catalog()
    player = AnimationPlayer()
    assert player.play("idle", catalog.animations["idle"])
    qt_app.processEvents()
    old_movie = player.active_movie
    assert player._movies
    player.clear()
    assert not player.is_playing
    assert player.active_movie is None
    assert not player._movies
    assert not player._frames
    assert not player._end_of_cycle.isActive()
    assert not player._watchdog.isActive()
    assert player.current_pixmap.isNull()
    assert player.play("idle", catalog.animations["idle"])
    assert player.active_movie is not old_movie
    player.clear()


def test_v2_feeding_states_play_and_release_movie(qt_app, tmp_path):
    from kanshan_pet.ui.animation_catalog import load_catalog
    from kanshan_pet.ui.animation_player import AnimationPlayer
    from tests.test_outfit_catalog import make_outfit

    catalog = load_catalog(make_outfit(tmp_path, full=True))
    player = AnimationPlayer()
    finished = QSignalSpy(player.finished)
    try:
        assert player.play("feeding_wait", catalog.animations["feeding_wait"])
        qt_app.processEvents()
        assert player.active_name == "feeding_wait"
        assert player.is_playing
        assert player.play("feeding_thinking", catalog.animations["feeding_thinking"])
        assert player.active_name == "feeding_thinking"
        assert player.play("feeding_celebrate", catalog.animations["feeding_celebrate"])
        assert finished.wait(3000)
        assert finished.at(0)[0] == "feeding_celebrate"
        assert not player.is_playing
    finally:
        player.stop()
    assert not player._end_of_cycle.isActive()
    assert not player._watchdog.isActive()


def test_new_feeding_gifs_have_transparency_and_bounded_celebration(qt_app):
    from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST
    from kanshan_pet.ui.outfit_catalog_loader import OutfitCatalogLoader

    catalog = OutfitCatalogLoader(DEFAULT_MANIFEST.parent).load("classic")
    for name in ("feeding_wait", "feeding_thinking", "feeding_celebrate"):
        spec = catalog.animations[name]
        reader = QImageReader(str(spec.path))
        duration = 0
        bottom_edges = []
        for _ in range(reader.imageCount()):
            image = reader.read()
            assert not image.isNull()
            assert image.pixelColor(0, 0).alpha() == 0
            visible = QRegion(QBitmap.fromImage(image.createAlphaMask())).boundingRect()
            assert spec.source_box.contains(visible)
            bottom_edges.append(visible.bottom())
            duration += reader.nextImageDelay()
        if name == "feeding_celebrate":
            assert not spec.repeat
            assert duration == spec.max_duration_ms == 1800
        else:
            assert spec.repeat
            if name == "feeding_wait":
                assert max(bottom_edges) - min(bottom_edges) >= 10
