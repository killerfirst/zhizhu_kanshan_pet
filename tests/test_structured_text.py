from kanshan_pet.ocr.structured_text import build_structured_text


def _box(left, top, right, bottom):
    return [[left, top], [right, top], [right, bottom], [left, bottom]]


def test_structured_text_orders_visual_rows_and_blocks_left_to_right():
    result = build_structured_text(
        "原始输入顺序",
        ["右下", "左上", "右上", "左下"],
        [_box(100, 30, 150, 50), _box(10, 0, 60, 20), _box(100, 0, 150, 20), _box(10, 30, 60, 50)],
    )

    assert result == "左上右上\n左下右下"


def test_structured_text_groups_baseline_shifted_blocks_in_one_row():
    result = build_structured_text(
        "原文",
        ["print", "(value)"],
        [_box(10, 4, 48, 20), _box(52, 7, 100, 22)],
    )

    assert result == "print (value)"


def test_structured_text_joins_adjacent_cjk_without_spaces():
    result = build_structured_text(
        "原文",
        ["正在处理", "这两件事"],
        [_box(10, 0, 80, 20), _box(90, 0, 160, 20)],
    )

    assert result == "正在处理这两件事"


def test_structured_text_uses_original_text_when_boxes_are_missing_or_invalid():
    raw_text = "保持原文顺序\n第二行"

    assert build_structured_text(raw_text, ["第一块"], None) == raw_text
    assert build_structured_text(raw_text, ["第一块", "第二块"], [_box(0, 0, 10, 10)]) == raw_text
    invalid_box = [[[0, 0], [1, 0], [float("nan"), 1], [0, 1]]]
    assert build_structured_text(raw_text, ["第一块"], invalid_box) == raw_text
    assert build_structured_text(raw_text, ["第一块"], [[[0, 0], [1, 0]]]) == raw_text


def test_structured_text_preserves_available_text_and_handles_empty_input():
    assert build_structured_text("", (), ()) == ""
    assert (
        build_structured_text("可用原文", ["", "  "], [_box(0, 0, 10, 10), _box(20, 0, 30, 10)])
        == "可用原文"
    )
