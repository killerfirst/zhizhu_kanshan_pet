import random

import pytest
from kanshan_pet.ui.dialogue_lines import LINES, DialogueLineSelector, choose_feedback_line


class StubRandom(random.Random):
    def __init__(self, value):
        super().__init__(41)
        self.value = value

    def random(self):
        return self.value

    def shuffle(self, choices):
        pass


@pytest.mark.parametrize("value,expected", [(0.299, True), (0.3, False), (0.9, False)])
def test_probability_boundary(value, expected):
    selector = DialogueLineSelector(StubRandom(value))
    assert (selector.choose_line("click") is not None) is expected


def test_each_event_has_own_fixed_lines_and_independent_rounds(monkeypatch):
    monkeypatch.setitem(LINES, "click", ("click 1", "click 2"))
    monkeypatch.setitem(LINES, "drag_release", ("drag 1", "drag 2"))
    selector = DialogueLineSelector(StubRandom(0))
    for index in (1, 0, 1, 0):
        assert selector.choose_line("click") == LINES["click"][index]
        assert selector.choose_line("drag_release") == LINES["drag_release"][index]


def test_unknown_event_has_no_line():
    assert DialogueLineSelector(StubRandom(0)).choose_line("idle") is None


def test_missed_triggers_do_not_consume_lines(monkeypatch):
    monkeypatch.setitem(LINES, "click", ("click 1", "click 2"))
    rng = StubRandom(0)
    selector = DialogueLineSelector(rng)
    first = selector.choose_line("click")
    rng.value = 0.3
    for _ in range(10):
        assert selector.choose_line("click") is None
    rng.value = 0
    assert selector.choose_line("click") != first
    assert selector.choose_line("click") == first


def test_large_pool_draws_all_unique_lines_before_repeating(monkeypatch):
    lines = tuple(f"synthetic line {index}" for index in range(500))
    monkeypatch.setitem(LINES, "click", (*lines, lines[0], "", "   "))
    selector = DialogueLineSelector(StubRandom(0))
    draws = [selector.choose_line("click") for _ in range(1500)]
    for start in range(0, len(draws), 500):
        assert set(draws[start : start + 500]) == set(lines)
    assert all(a != b for a, b in zip(draws, draws[1:], strict=False))


def test_empty_and_single_line_pools_are_safe(monkeypatch):
    monkeypatch.setitem(LINES, "click", ("", " "))
    monkeypatch.setitem(LINES, "drag_release", ("only one", "only one"))
    selector = DialogueLineSelector(StubRandom(0))
    assert selector.choose_line("click") is None
    assert (
        selector.choose_line("drag_release") == selector.choose_line("drag_release") == "only one"
    )


def test_ocr_no_text_uses_separate_fixed_feedback_without_daily_probability():
    class ChoiceOnly:
        def choice(self, choices):
            return choices[0]

        def random(self):
            raise AssertionError("OCR feedback must bypass daily probability")

    assert choose_feedback_line("ocr_no_text", ChoiceOnly()) == "对不起啊，我看不清，再拍一次吧。"


def test_deployed_click_pool_has_unique_entries_and_completes_whole_round():
    lines = LINES["click"]
    assert len(lines) >= 2 and all(line.strip() for line in lines)
    unique_lines = tuple(dict.fromkeys(line.strip() for line in lines))
    selector = DialogueLineSelector(StubRandom(0))
    first_round = [selector.choose_line("click") for _ in unique_lines]
    assert set(first_round) == set(unique_lines)
    assert selector.choose_line("click") != first_round[-1]
