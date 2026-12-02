"""Discover and revalidate local GIF outfits without activating them."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from kanshan_pet.domain.outfit import CharacterCatalog

from .animation_catalog import load_catalog, load_classic_catalog


@dataclass(frozen=True)
class OutfitChoice:
    outfit_id: str
    display_name: str
    available: bool
    reason: str = ""


class OutfitCatalogLoader:
    def __init__(self, character_root: Path) -> None:
        self.character_root = Path(character_root)

    def load(self, outfit_id: str) -> CharacterCatalog:
        if outfit_id == "classic":
            return load_classic_catalog(self.character_root / "manifest.json")
        if (
            not isinstance(outfit_id, str)
            or re.fullmatch(r"[a-z0-9][a-z0-9_-]*", outfit_id) is None
        ):
            raise ValueError("invalid outfit id")
        outfits = self.character_root / "outfits"
        if outfits.is_symlink() or outfits.is_junction():
            raise ValueError("invalid outfit path: linked outfits directory")
        root = load_catalog(self.character_root / "manifest.json")
        manifest = outfits / outfit_id / "manifest.json"
        if not manifest.is_file():
            raise ValueError(f"outfit unavailable: {outfit_id}")
        catalog = load_catalog(manifest, expected_display_size=root.display_size)
        if catalog.outfit_id != outfit_id:
            raise ValueError(f"invalid outfit catalog: {outfit_id}")
        return catalog

    def discover(self) -> tuple[OutfitChoice, ...]:
        choices = [self._choice("classic")]
        outfits = self.character_root / "outfits"
        try:
            folders = sorted(
                (
                    path
                    for path in outfits.iterdir()
                    if path.is_dir() and (path / "manifest.json").is_file()
                ),
                key=lambda p: p.name,
            )
        except FileNotFoundError:
            folders = []
        except OSError:
            folders = []
        choices.extend(self._choice(path.name) for path in folders if path.name != "classic")
        return tuple(choices)

    def _choice(self, outfit_id: str) -> OutfitChoice:
        try:
            catalog = self.load(outfit_id)
        except ValueError as exc:
            if str(exc).startswith("素材待替换："):
                manifest = self.character_root / "outfits" / outfit_id / "manifest.json"
                try:
                    name = json.loads(manifest.read_text(encoding="utf-8")).get("display_name")
                    if isinstance(name, str) and name.strip():
                        return OutfitChoice(outfit_id, name.strip(), False, str(exc))
                except (OSError, ValueError, AttributeError):
                    pass
            return OutfitChoice(outfit_id, outfit_id, False, str(exc))
        return OutfitChoice(outfit_id, catalog.display_name, True)
