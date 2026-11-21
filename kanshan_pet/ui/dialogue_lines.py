"""Fixed local dialogue pools and their interaction trigger probability."""

import random
from typing import Literal

LINES = {
    "click": ("你好呀！", "今天有什么新发现？"),
    "drag_release": ("这个位置看起来不错。", "换个角度看世界！"),
}
FEEDBACK_LINES = {"ocr_no_text": ("对不起啊，我看不清，再拍一次吧。",)}


def choose_line(event: Literal["click", "drag_release"], rng: random.Random) -> str | None:
    choices = LINES.get(event)
    if not choices or rng.random() >= 0.3:
        return None
    return rng.choice(choices)


def choose_feedback_line(event: Literal["ocr_no_text"], rng: random.Random) -> str:
    return rng.choice(FEEDBACK_LINES[event])
