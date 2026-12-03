"""Validated outfit data and within-outfit logical animation resolution."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QRect

CORE_STATES = frozenset({"idle", "clicked", "dragging"})
OPTIONAL_STATES = frozenset(
    {
        "reading",
        "thinking",
        "answering",
        "error",
        "feeding_wait",
        "feeding_thinking",
        "feeding_celebrate",
        "chewing",
    }
)


@dataclass(frozen=True)
class AnimationSpec:
    path: Path
    repeat: bool
    source_box: QRect
    max_duration_ms: int


@dataclass(frozen=True)
class CharacterCatalog:
    display_size: int
    animations: dict[str, AnimationSpec]
    variants: dict[str, tuple[AnimationSpec, ...]]
    idle_actions: tuple[AnimationSpec, ...]
    idle_action_interval_ms: int
    outfit_id: str = "classic"
    display_name: str = "经典看山"


def resolve_animation(catalog: CharacterCatalog, state: str) -> AnimationSpec:
    """Find a known state inside this catalog, falling back to its own idle."""
    if state not in CORE_STATES | OPTIONAL_STATES:
        raise ValueError(f"unknown animation state: {state}")
    fallback = (
        catalog.animations.get("thinking", catalog.animations["idle"])
        if state == "feeding_thinking"
        else catalog.animations["idle"]
    )
    return catalog.animations.get(state, fallback)
