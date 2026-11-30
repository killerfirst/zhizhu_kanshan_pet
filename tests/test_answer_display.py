"""Answer routing depends on structure and measured bubble capacity."""

import pytest
from kanshan_pet.ui.answer_display import choose_answer_surface


@pytest.mark.parametrize(
    "text",
    [
        "这是一个简短回答。",
        "核心结论：先确认问题。",
        "可以在设置中查看。",
        "参考 https://example.invalid/path 即可。",
        "`x = 1` 是行内示例。",
        "公式 E=mc² 表示能量关系。",
    ],
)
def test_single_readable_unit_uses_bubble(text):
    assert choose_answer_surface(text, fits_one_bubble_page=True) == "bubble"


@pytest.mark.parametrize(
    "text",
    [
        "```python\nprint('hi')\n```",
        "```diff\n+answer\n```",
        "| 项目 | 结论 |\n| --- | --- |\n| A | B |",
        "## 结论\n下面是解释。",
        "1. 第一步\n2. 第二步",
        "- 首先\n- 然后",
        "第一段解释。\n\n第二段解释。",
        "$$\na=b+c\n$$",
        "a = b + c\nb = d + e",
    ],
)
def test_structured_answer_uses_card_even_when_short(text):
    assert choose_answer_surface(text, fits_one_bubble_page=True) == "card"


def test_continuous_explanation_uses_actual_bubble_capacity():
    text = "这是没有结构标记的连续解释。" * 8
    assert choose_answer_surface(text, fits_one_bubble_page=True) == "bubble"
    assert choose_answer_surface(text, fits_one_bubble_page=False) == "card"
