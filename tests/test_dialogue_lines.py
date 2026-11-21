import pytest
from kanshan_pet.ui.dialogue_lines import choose_feedback_line, choose_line


class StubRandom:
    def __init__(self, value):
        self.value = value

    def random(self):
        return self.value

    def choice(self, choices):
        return choices[-1]


@pytest.mark.parametrize("value,expected", [(0.299, True), (0.3, False), (0.9, False)])
def test_probability_boundary(value, expected):
    assert (choose_line("click", StubRandom(value)) is not None) is expected


def test_each_event_has_own_fixed_lines():
    assert choose_line("click", StubRandom(0)) == "今天有什么新发现？"
    assert choose_line("drag_release", StubRandom(0)) == "换个角度看世界！"


def test_unknown_event_has_no_line():
    assert choose_line("idle", StubRandom(0)) is None


def test_ocr_no_text_uses_separate_fixed_feedback_without_daily_probability():
    class ChoiceOnly:
        def choice(self, choices):
            return choices[0]

        def random(self):
            raise AssertionError("OCR feedback must bypass daily probability")

    assert choose_feedback_line("ocr_no_text", ChoiceOnly()) == "对不起啊，我看不清，再拍一次吧。"
    assert choose_line("click", StubRandom(0)) in ("你好呀！", "今天有什么新发现？")
