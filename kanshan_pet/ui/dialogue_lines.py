"""Fixed local dialogue pools and their interaction trigger probability."""

import random
from typing import Literal

LINES = {
    "click": ("你好呀！", "今天有什么新发现？"),
    "drag_release": ("这个位置看起来不错。", "换个角度看世界！"),
}


def choose_line(event: Literal["click", "drag_release"], rng: random.Random) -> str | None:
    choices = LINES.get(event)
    if not choices or rng.random() >= 0.3:
        return None
    return rng.choice(choices)
