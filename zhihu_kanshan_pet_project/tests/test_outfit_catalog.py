"""Public loading contract for a single v2 GIF outfit."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST, load_catalog


def make_outfit(tmp_path: Path, *, full: bool = False) -> Path:
    root = tmp_path / "kanshan" / "outfits" / "winter"
    animations = root / "animations"
    animations.mkdir(parents=True)
    source = DEFAULT_MANIFEST.parent
    original = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
    names = list(original["animations"]) if full else ["idle", "clicked", "dragging"]
    entries = {name: original["animations"][name] for name in names}
    if full:
        entries["feeding_wait"] = dict(entries["idle"])
        entries["feeding_thinking"] = dict(entries["thinking"])
        entries["chewing"] = dict(entries["clicked"])
        entries["feeding_celebrate"] = dict(entries["answering"])
    for name in {entry["file"] for entry in entries.values()}:
        shutil.copyfile(source / "animations" / name, animations / name)
    original.update(
        schema_version=2,
        display_name="冬装",
        animations=entries,
        variants={},
        idle_actions=[],
        idle_action_interval_ms=0,
    )
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps(original), encoding="utf-8")
    return manifest


def change_manifest(manifest: Path, update) -> None:
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    update(raw)
    manifest.write_text(json.dumps(raw), encoding="utf-8")


def test_v1_default_remains_classic():
    catalog = load_catalog()
    assert catalog.outfit_id == "classic"
    assert catalog.display_name == "经典看山"
    assert catalog.display_size == 128
    assert set(catalog.animations) == {
        "idle",
        "clicked",
        "dragging",
        "reading",
        "thinking",
        "answering",
        "error",
    }


@pytest.mark.parametrize("full", [False, True])
def test_v2_minimal_and_full_pack_load(tmp_path, full):
    catalog = load_catalog(make_outfit(tmp_path, full=full), expected_display_size=128)
    assert catalog.outfit_id == "winter"
    assert catalog.display_name == "冬装"
    assert set(catalog.animations) == (
        {
            "idle",
            "clicked",
            "dragging",
            "reading",
            "thinking",
            "answering",
            "error",
            "feeding_wait",
            "feeding_thinking",
            "chewing",
            "feeding_celebrate",
        }
        if full
        else {"idle", "clicked", "dragging"}
    )
    assert all(
        spec.path.is_relative_to(tmp_path / "kanshan" / "outfits" / "winter")
        for spec in catalog.animations.values()
    )
    if full:
        assert catalog.animations["feeding_wait"].repeat is True
        assert catalog.animations["feeding_thinking"].repeat is True
        assert catalog.animations["chewing"].repeat is False
        assert catalog.animations["chewing"].max_duration_ms > 0
        assert catalog.animations["feeding_celebrate"].repeat is False


@pytest.mark.parametrize(
    ("mutation", "reason"),
    [
        (lambda raw: raw.update(schema_version=3), "version"),
        (lambda raw: raw["animations"].pop("idle"), "idle"),
        (
            lambda raw: raw["animations"].update(unknown=raw["animations"]["idle"]),
            "unknown animation",
        ),
        (lambda raw: raw.update(display_name="  "), "display name"),
        (lambda raw: raw.update(display_size="128"), "display size"),
        (
            lambda raw: raw["animations"]["idle"].update(repeat=False, max_duration_ms=1000),
            "repeat",
        ),
        (lambda raw: raw["animations"]["clicked"].update(max_duration_ms=0), "duration"),
        (lambda raw: raw["animations"]["idle"].update(source_box=[0, 0, 10000, 1]), "source box"),
        (lambda raw: raw["animations"]["idle"].update(file="../idle.gif"), "path"),
        (lambda raw: raw["animations"]["idle"].update(file="C:/idle.gif"), "path"),
    ],
)
def test_v2_invalid_manifest_rejected_without_affecting_classic(tmp_path, mutation, reason):
    manifest = make_outfit(tmp_path)
    change_manifest(manifest, mutation)
    with pytest.raises(ValueError, match=reason):
        load_catalog(manifest, expected_display_size=128)
    assert load_catalog().outfit_id == "classic"


def test_v2_bad_json_missing_or_broken_gif_and_size_mismatch(tmp_path):
    manifest = make_outfit(tmp_path)
    with pytest.raises(ValueError, match="display size"):
        load_catalog(manifest, expected_display_size=256)
    (manifest.parent / "animations" / "idle.gif").unlink()
    with pytest.raises(ValueError, match="missing animation"):
        load_catalog(manifest)
    (manifest.parent / "animations" / "idle.gif").write_bytes(b"not a gif")
    with pytest.raises(ValueError, match="invalid animation"):
        load_catalog(manifest)
    manifest.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="manifest"):
        load_catalog(manifest)


def test_v2_rejects_non_gif_bytes_with_gif_extension(tmp_path):
    manifest = make_outfit(tmp_path)
    shutil.copyfile(
        Path("tests/assets/synthetic_world.png"), manifest.parent / "animations/idle.gif"
    )
    change_manifest(manifest, lambda raw: raw["animations"]["idle"].update(source_box=[0, 0, 1, 1]))
    with pytest.raises(ValueError, match="invalid animation"):
        load_catalog(manifest)


@pytest.mark.parametrize(
    "state", ["feeding_wait", "feeding_thinking", "chewing", "feeding_celebrate"]
)
def test_v2_rejects_wrong_feeding_repeat_policy(tmp_path, state):
    manifest = make_outfit(tmp_path, full=True)
    change_manifest(
        manifest,
        lambda raw: raw["animations"][state].update(
            repeat=state not in {"feeding_wait", "feeding_thinking"}, max_duration_ms=1000
        ),
    )
    with pytest.raises(ValueError, match="repeat"):
        load_catalog(manifest)


def test_v2_rejects_invalid_outfit_directory_name(tmp_path):
    manifest = make_outfit(tmp_path)
    bad = manifest.parent.parent / "Bad Name"
    manifest.parent.rename(bad)
    with pytest.raises(ValueError, match="outfit id"):
        load_catalog(bad / "manifest.json")


def test_v2_rejects_gif_symlink_outside_pack(tmp_path):
    manifest = make_outfit(tmp_path)
    outside = tmp_path / "outside.gif"
    shutil.copyfile(DEFAULT_MANIFEST.parent / "animations" / "idle.gif", outside)
    local = manifest.parent / "animations" / "idle.gif"
    local.unlink()
    try:
        os.symlink(outside, local)
    except OSError as exc:
        pytest.skip(f"symlink unavailable: {exc}")
    with pytest.raises(ValueError, match="path"):
        load_catalog(manifest)


def test_v2_rejects_outfit_directory_link_outside_outfits(tmp_path):
    manifest = make_outfit(tmp_path)
    outside = tmp_path / "external_pack"
    manifest.parent.rename(outside)
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(manifest.parent), str(outside)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            pytest.skip(f"junction unavailable: {result.stderr}")
    else:
        os.symlink(outside, manifest.parent)
    with pytest.raises(ValueError, match="outfit.*path"):
        load_catalog(manifest)


def test_v2_rejects_animations_directory_link_outside_pack(tmp_path):
    manifest = make_outfit(tmp_path)
    animations = manifest.parent / "animations"
    outside = tmp_path / "external_animations"
    animations.rename(outside)
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(animations), str(outside)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            pytest.skip(f"junction unavailable: {result.stderr}")
    else:
        os.symlink(outside, animations)
    with pytest.raises(ValueError, match="animation.*path"):
        load_catalog(manifest)


def test_documented_minimal_manifest_loads(tmp_path):
    example = Path("docs/design/OUTFIT-PACK.md").read_text(encoding="utf-8")
    raw = json.loads(example.split("```json\n", 1)[1].split("\n```", 1)[0])
    root = tmp_path / "kanshan" / "outfits" / "winter"
    animations = root / "animations"
    animations.mkdir(parents=True)
    for name in ("idle.gif", "clicked.gif", "dragging.gif"):
        shutil.copyfile(DEFAULT_MANIFEST.parent / "animations" / name, animations / name)
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    assert set(load_catalog(manifest, expected_display_size=128).animations) == {
        "idle",
        "clicked",
        "dragging",
    }
