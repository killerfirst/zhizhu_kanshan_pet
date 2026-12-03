"""Recalibrate feeding GIF crop boxes after replacing local outfit artwork."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PySide6.QtCore import QRect
from PySide6.QtGui import QBitmap, QGuiApplication, QImageReader, QRegion

from kanshan_pet.ui.animation_catalog import DEFAULT_MANIFEST

FEEDING_STATES = ("feeding_wait", "feeding_thinking", "feeding_celebrate")


def measure_gif(path: Path) -> tuple[list[int], int, int]:
    """Measure the union of all visible frames using the player's alpha-mask rule."""
    reader = QImageReader(str(path))
    frames = reader.imageCount()
    if not reader.canRead() or bytes(reader.format()).lower() != b"gif" or frames < 2:
        raise ValueError(f"无法读取多帧 GIF：{path}")
    visible = QRect()
    duration = 0
    for _ in range(frames):
        frame = reader.read()
        if frame.isNull():
            raise ValueError(f"GIF 帧解码失败：{path}")
        visible = visible.united(QRegion(QBitmap.fromImage(frame.createAlphaMask())).boundingRect())
        duration += reader.nextImageDelay()
    if visible.isEmpty():
        raise ValueError(f"GIF 没有可见内容：{path}")
    return [visible.x(), visible.y(), visible.width(), visible.height()], frames, duration


def refresh(root: Path) -> list[str]:
    """Validate every configured feeding asset before updating any manifest."""
    manifests = [root / "feeding.json", *sorted((root / "outfits").glob("*/manifest.json"))]
    changes = []
    messages = []
    for manifest in manifests:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        entries = data if manifest.name == "feeding.json" else data["animations"]
        if any(
            (path := manifest.parent / "animations" / entries[name]["file"]).is_file()
            and path.stat().st_size == 0
            for name in FEEDING_STATES
            if name in entries
        ):
            messages.append(f"{manifest.parent.name}: 投喂素材待替换，跳过")
            continue
        changed = False
        for name in FEEDING_STATES:
            if name not in entries:
                continue
            entry = entries[name]
            filename = f"{name}.gif"
            animations = manifest.parent / "animations"
            path = animations / filename
            if entry["file"] != filename or not path.resolve().is_relative_to(animations.resolve()):
                raise ValueError(f"投喂动画必须使用约定的文件名：{path}")
            box, frames, duration = measure_gif(path)
            if entry["source_box"] != box:
                entry["source_box"] = box
                changed = True
            messages.append(f"{manifest.parent.name}/{filename}: {frames} 帧, {duration} ms, {box}")
        if changed:
            changes.append((manifest, data))
    for manifest, data in changes:
        # Only configuration is changed. Original GIF bytes remain untouched.
        manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return messages


def main() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication.instance() or QGuiApplication([])
    try:
        for message in refresh(DEFAULT_MANIFEST.parent):
            print(message)
    finally:
        app.quit()


if __name__ == "__main__":
    main()
