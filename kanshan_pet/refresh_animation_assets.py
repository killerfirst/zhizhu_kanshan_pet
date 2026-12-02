"""Calibrate every configured GIF after replacing an outfit's artwork."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from PySide6.QtGui import QGuiApplication

from kanshan_pet.refresh_feeding_assets import measure_gif
from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST


def refresh(root: Path, outfit: str = "all") -> list[str]:
    """Calibrate complete packs; skip unfinished, zero-byte asset templates."""
    packs = []
    if outfit in {"all", "classic"}:
        packs.append([root / "manifest.json", root / "feeding.json"])
    packs.extend(
        [manifest]
        for manifest in sorted((root / "outfits").glob("*/manifest.json"))
        if outfit in {"all", manifest.parent.name}
    )
    if not packs:
        raise ValueError(f"没有找到装扮：{outfit}")
    messages = []
    for pack in packs:
        documents = [(path, json.loads(path.read_text(encoding="utf-8"))) for path in pack]
        entries = []
        for path, data in documents:
            if path.name == "feeding.json":
                entries.extend(data.values())
            else:
                entries.extend(data["animations"].values())
                for variants in data.get("variants", {}).values():
                    entries.extend(variants)
                entries.extend(data.get("idle_actions", []))
        animations = pack[0].parent / "animations"
        missing = []
        for entry in entries:
            path = animations / entry["file"]
            if not path.resolve().is_relative_to(animations.resolve()):
                raise ValueError(f"GIF 路径越界：{path}")
            if not path.is_file() or path.stat().st_size == 0:
                missing.append(path.name)
        if missing:
            messages.append(f"{pack[0].parent.name}: 素材待替换（{len(missing)} 个），跳过")
            continue
        for entry in entries:
            path = animations / entry["file"]
            box, frames, duration = measure_gif(path)
            entry["source_box"] = box
            if not entry["repeat"]:
                # Leave room for GUI scheduling/decode overhead; the player
                # normally finishes on the final frame, not at this limit.
                entry["max_duration_ms"] = (
                    1800
                    if path.name == "feeding_celebrate.gif"
                    else duration + (duration // 2 if duration >= 3000 else 500)
                )
            messages.append(f"{pack[0].parent.name}/{path.name}: {frames} 帧, {duration} ms, {box}")
        for path, data in documents:
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return messages


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outfit", default="all", help="classic, pixel, other outfit ID, or all")
    args = parser.parse_args()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication.instance() or QGuiApplication([])
    try:
        for message in refresh(DEFAULT_MANIFEST.parent, args.outfit):
            print(message)
    finally:
        app.quit()


if __name__ == "__main__":
    main()
