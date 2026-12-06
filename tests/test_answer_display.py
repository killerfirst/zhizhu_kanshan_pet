"""Answer routing depends on mode, structure and measured bubble capacity."""

import pytest
from kanshan_pet.ui.answer_display import (
    choose_answer_surface,
    markdown_to_plain_text,
    preview_text,
)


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


def test_fast_mode_uses_bubble_regardless_of_structure_or_length():
    long_markdown = "## 结论\n\n**核心**是：\n\n```python\nprint('x')\n```\n\n" + "解释。" * 200
    assert (
        choose_answer_surface(long_markdown, fits_one_bubble_page=False, answer_mode="fast")
        == "bubble"
    )
    assert (
        choose_answer_surface("短答。", fits_one_bubble_page=True, answer_mode="fast") == "bubble"
    )


def test_deep_mode_uses_card_regardless_of_length():
    assert choose_answer_surface("短答。", fits_one_bubble_page=True, answer_mode="deep") == "card"
    assert (
        choose_answer_surface("连续解释。" * 30, fits_one_bubble_page=False, answer_mode="deep")
        == "card"
    )


@pytest.mark.parametrize(
    ("markdown", "plain"),
    [
        ("## 结论\n下面是解释。", "结论\n下面是解释。"),
        ("**加粗**文本", "加粗文本"),
        ("__下划线强调__", "下划线强调"),
        ("~~删除~~内容", "删除内容"),
        ("`x = 1` 是行内示例", "x = 1 是行内示例"),
        ("```python\nprint('hi')\n```", "print('hi')"),
        ("看 [链接](https://example.invalid) 即可", "看 链接 即可"),
        ("![图片](https://example.invalid/a.png)", "图片"),
        ("> 引用的一句话", "引用的一句话"),
        ("- 首先\n- 然后", "首先\n然后"),
        ("1. 第一步\n2. 第二步", "第一步\n第二步"),
        ("| 项目 | 结论 |\n| --- | --- |\n| A | B |", "项目  结论\nA  B"),
        ("普通段落不加任何标记。", "普通段落不加任何标记。"),
    ],
)
def test_markdown_to_plain_text_strips_cosmetic_markers(markdown, plain):
    assert markdown_to_plain_text(markdown) == plain


def test_markdown_to_plain_text_preserves_code_fence_content():
    text = "```\n第一行代码\n第二行代码\n```"
    assert markdown_to_plain_text(text) == "第一行代码\n第二行代码"


def test_markdown_to_plain_text_empty():
    assert markdown_to_plain_text("") == ""
    assert markdown_to_plain_text("   \n  ") == ""


def test_preview_text_returns_short_text_unchanged():
    assert preview_text("一句话结论。") == "一句话结论。"


def test_preview_text_truncates_long_text_with_ellipsis():
    long_text = "先给出核心结论。" + "后续详细解释内容" * 50
    preview = preview_text(long_text)
    assert len(preview) < len(long_text)
    assert preview.endswith("……")
    assert preview.startswith("先给出核心结论。")


def test_preview_text_prefers_sentence_boundary():
    text = "第一句结论。" + "补充" * 200
    preview = preview_text(text)
    assert preview.startswith("第一句结论。")
    assert "……" in preview
