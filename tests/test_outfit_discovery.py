"""A new valid GIF directory is discoverable without a code branch."""

import json
import os
import shutil
import subprocess

import pytest
from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST
from kanshan_pet.ui.outfit_catalog_loader import OutfitCatalogLoader


def make_character_root(tmp_path):
    root = tmp_path / "kanshan"
    root.mkdir(parents=True)
    source = DEFAULT_MANIFEST.parent
    shutil.copyfile(source / "manifest.json", root / "manifest.json")
    (root / "animations").mkdir()
    for gif in (source / "animations").glob("*.gif"):
        shutil.copyfile(gif, root / "animations" / gif.name)
    return root


def add_outfit(root, name, *, states=("idle", "clicked", "dragging")):
    folder = root / "outfits" / name
    (folder / "animations").mkdir(parents=True)
    raw = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    raw["schema_version"] = 2
    raw["display_name"] = name
    raw["animations"] = {state: raw["animations"][state] for state in states}
    raw["variants"] = {}
    raw["idle_actions"] = []
    for entry in raw["animations"].values():
        shutil.copyfile(root / "animations" / entry["file"], folder / "animations" / entry["file"])
    (folder / "manifest.json").write_text(json.dumps(raw), encoding="utf-8")
    return folder


def test_discovery_lists_classic_and_new_packs_without_code_changes(tmp_path):
    root = make_character_root(tmp_path)
    add_outfit(root, "winter")
    add_outfit(root, "spring")
    choices = OutfitCatalogLoader(root).discover()
    assert [(item.outfit_id, item.available) for item in choices] == [
        ("classic", True),
        ("spring", True),
        ("winter", True),
    ]


def test_bad_pack_is_unavailable_without_hiding_good_pack(tmp_path):
    root = make_character_root(tmp_path)
    add_outfit(root, "winter")
    broken = add_outfit(root, "broken")
    (broken / "animations" / "idle.gif").unlink()
    choices = {item.outfit_id: item for item in OutfitCatalogLoader(root).discover()}
    assert choices["winter"].available
    assert not choices["broken"].available
    assert choices["broken"].reason


def test_load_revalidates_after_discovery_and_rejects_unknown_id(tmp_path):
    root = make_character_root(tmp_path)
    folder = add_outfit(root, "winter")
    loader = OutfitCatalogLoader(root)
    assert loader.discover()[1].available
    (folder / "animations" / "idle.gif").unlink()
    with pytest.raises(ValueError, match="animation"):
        loader.load("winter")
    with pytest.raises(ValueError, match="outfit"):
        loader.load("../escape")


def test_wrong_display_size_is_unavailable(tmp_path):
    root = make_character_root(tmp_path)
    folder = add_outfit(root, "winter")
    manifest = folder / "manifest.json"
    raw = json.loads(manifest.read_text(encoding="utf-8"))
    raw["display_size"] = 256
    manifest.write_text(json.dumps(raw), encoding="utf-8")
    assert not OutfitCatalogLoader(root).discover()[1].available


def test_reserved_classic_directory_cannot_duplicate_root_choice(tmp_path):
    root = make_character_root(tmp_path)
    add_outfit(root, "classic")
    choices = OutfitCatalogLoader(root).discover()
    assert [choice.outfit_id for choice in choices] == ["classic"]


def test_linked_outfits_container_cannot_load_external_pack(tmp_path):
    root = make_character_root(tmp_path / "inside")
    external = make_character_root(tmp_path / "outside")
    add_outfit(external, "winter")
    link = root / "outfits"
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(external / "outfits")],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode:
            pytest.skip(f"junction unavailable: {result.stderr}")
    else:
        os.symlink(external / "outfits", link)
    with pytest.raises(ValueError, match="path"):
        OutfitCatalogLoader(root).load("winter")
    choices = {choice.outfit_id: choice for choice in OutfitCatalogLoader(root).discover()}
    assert not choices["winter"].available


def test_legacy_manifest_inside_outfits_is_unavailable(tmp_path):
    root = make_character_root(tmp_path)
    folder = add_outfit(root, "winter")
    for gif in (root / "animations").glob("*.gif"):
        shutil.copyfile(gif, folder / "animations" / gif.name)
    shutil.copyfile(root / "manifest.json", folder / "manifest.json")
    loader = OutfitCatalogLoader(root)
    with pytest.raises(ValueError, match="outfit"):
        loader.load("winter")
    choice = {item.outfit_id: item for item in loader.discover()}["winter"]
    assert not choice.available
