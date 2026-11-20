import pytest
from kanshan_pet.ui.dialogue_lines import choose_line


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
