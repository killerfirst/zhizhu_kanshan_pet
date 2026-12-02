"""Small, validated catalog for the Kanshan GIF character pack."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtGui import QImageReader

from kanshan_pet.domain.outfit import (
    CORE_STATES,
    OPTIONAL_STATES,
    AnimationSpec,
    CharacterCatalog,
)

DEFAULT_MANIFEST = Path(__file__).parents[1] / "assets/characters/kanshan/manifest.json"


def load_classic_catalog(manifest: Path = DEFAULT_MANIFEST) -> CharacterCatalog:
    """Load the bundled feeding animations alongside the legacy classic manifest."""
    catalog = load_catalog(manifest)
    if manifest.resolve() != DEFAULT_MANIFEST.resolve():
        return catalog
    try:
        entries = json.loads(manifest.with_name("feeding.json").read_text(encoding="utf-8"))
        if not isinstance(entries, dict):
            return catalog
    except (OSError, ValueError):
        return catalog
    specs = {}
    for name in ("feeding_wait", "feeding_thinking", "feeding_celebrate", "chewing"):
        try:
            spec = _animation_spec(entries[name], manifest.parent / "animations")
            if spec.repeat == (name in {"feeding_wait", "feeding_thinking"}):
                specs[name] = spec
        except (OSError, KeyError, ValueError, TypeError):
            # One missing optional GIF should not disable the other valid actions.
            continue
    return replace(catalog, animations=catalog.animations | specs)


def _animation_spec(raw: dict, animations_dir: Path) -> AnimationSpec:
    if not isinstance(raw, dict):
        raise ValueError("invalid animation entry")
    filename = raw.get("file")
    if (
        not isinstance(filename, str)
        or Path(filename).name != filename
        or not filename.endswith(".gif")
    ):
        raise ValueError("invalid animation path")
    path = animations_dir / filename
    if not path.resolve().is_relative_to(animations_dir.resolve()):
        raise ValueError(f"invalid animation path: {filename}")
    if not path.is_file():
        raise ValueError(f"missing animation file: {filename}")
    if path.stat().st_size == 0:
        raise ValueError(f"素材待替换：{filename}")
    reader = QImageReader(str(path))
    if not reader.canRead() or bytes(reader.format()).lower() != b"gif" or reader.imageCount() < 1:
        raise ValueError(f"invalid animation file: {filename}")
    box = raw.get("source_box")
    if not isinstance(box, list) or len(box) != 4 or any(type(v) is not int for v in box):
        raise ValueError(f"invalid source box: {filename}")
    x, y, width, height = box
    size = reader.size()
    if (
        x < 0
        or y < 0
        or width <= 0
        or height <= 0
        or x + width > size.width()
        or y + height > size.height()
    ):
        raise ValueError(f"source box outside canvas: {filename}")
    repeat = raw.get("repeat")
    if type(repeat) is not bool:
        raise ValueError(f"invalid repeat policy: {filename}")
    max_duration_ms = raw.get("max_duration_ms", 0)
    if (
        type(max_duration_ms) is not int
        or max_duration_ms < 0
        or (not repeat and max_duration_ms == 0)
    ):
        raise ValueError(f"invalid duration limit: {filename}")
    return AnimationSpec(path, repeat, QRect(x, y, width, height), max_duration_ms)


def load_catalog(
    manifest: Path = DEFAULT_MANIFEST, *, expected_display_size: int | None = None
) -> CharacterCatalog:
    """Load only GIFs inside this character pack; raise on invalid configuration."""
    try:
        raw = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"invalid character manifest: {manifest}") from exc
    if not isinstance(raw, dict):
        raise ValueError("invalid character manifest structure")
    version = raw.get("schema_version")
    if version not in (1, 2) or type(version) is not int:
        raise ValueError("unsupported character manifest version")
    outfit_id = "classic"
    display_name = "经典看山"
    if version == 2:
        if manifest.is_symlink() or manifest.parent.is_symlink() or manifest.parent.is_junction():
            raise ValueError("invalid outfit path")
        outfit_id = manifest.parent.name
        if (
            manifest.name != "manifest.json"
            or manifest.parent.parent.name != "outfits"
            or re.fullmatch(r"[a-z0-9][a-z0-9_-]*", outfit_id) is None
            or outfit_id == "classic"
        ):
            raise ValueError("invalid outfit id or directory")
        display_name = raw.get("display_name")
        if not isinstance(display_name, str) or not display_name.strip():
            raise ValueError("invalid display name")
        display_name = display_name.strip()
    display_size = raw.get("display_size")
    if type(display_size) is not int or not 32 <= display_size <= 512:
        raise ValueError("invalid display size")
    if expected_display_size is not None and display_size != expected_display_size:
        raise ValueError("inconsistent display size")
    animations_dir = manifest.parent / "animations"
    if animations_dir.is_symlink() or animations_dir.is_junction():
        raise ValueError("invalid animation path: linked directory")
    entries = raw.get("animations")
    required = CORE_STATES
    optional = (
        OPTIONAL_STATES
        if version == 2
        else OPTIONAL_STATES - {"feeding_wait", "feeding_thinking", "chewing", "feeding_celebrate"}
    )
    if not isinstance(entries, dict):
        raise ValueError("invalid animations mapping")
    missing = required - set(entries)
    if missing:
        raise ValueError(f"missing required animations: {', '.join(sorted(missing))}")
    unknown = set(entries) - (required | optional)
    if unknown:
        raise ValueError(f"unknown animation states: {', '.join(sorted(map(str, unknown)))}")
    animations = {name: _animation_spec(spec, animations_dir) for name, spec in entries.items()}
    if (
        animations["clicked"].repeat
        or not animations["idle"].repeat
        or not animations["dragging"].repeat
        or any(
            not animations[name].repeat
            for name in ("reading", "thinking", "feeding_wait", "feeding_thinking")
            if name in animations
        )
        or any(
            animations[name].repeat
            for name in ("answering", "error", "chewing", "feeding_celebrate")
            if name in animations
        )
    ):
        raise ValueError("invalid action repeat policy")
    raw_variants = raw.get("variants", {})
    if not isinstance(raw_variants, dict) or any(
        key not in animations or not isinstance(value, list) for key, value in raw_variants.items()
    ):
        raise ValueError("invalid animation variants")
    variants = {
        key: tuple(_animation_spec(item, animations_dir) for item in values)
        for key, values in raw_variants.items()
    }
    if any(
        spec.repeat != animations[key].repeat for key, specs in variants.items() for spec in specs
    ):
        raise ValueError("variant repeat policy differs from its state")
    interval = raw.get("idle_action_interval_ms", 0)
    actions = raw.get("idle_actions", [])
    if type(interval) is not int or interval < 0 or not isinstance(actions, list):
        raise ValueError("invalid idle action schedule")
    idle_actions = tuple(_animation_spec(item, animations_dir) for item in actions)
    if any(spec.repeat for spec in idle_actions) or (idle_actions and interval <= 0):
        raise ValueError("idle actions must play once with a positive interval")
    return CharacterCatalog(
        display_size, animations, variants, idle_actions, interval, outfit_id, display_name
    )
