"""Random action selection without repeats within or across adjacent rounds."""

from random import Random


class ShuffleBag:
    """Draw each alternative once before reshuffling; never immediately repeat."""

    def __init__(self, rng: Random) -> None:
        self._rng = rng
        self._remaining: list[int] = []
        self._size = 0
        self._last: int | None = None

    def draw(self, size: int) -> int:
        if size <= 0:
            raise ValueError("empty animation pool")
        if self._size != size:
            self._size = size
            self._remaining.clear()
            self._last = None
        if not self._remaining:
            self._remaining = list(range(size))
            self._rng.shuffle(self._remaining)
            if size > 1 and self._remaining[-1] == self._last:
                self._remaining[-1], self._remaining[0] = (
                    self._remaining[0],
                    self._remaining[-1],
                )
        self._last = self._remaining.pop()
        return self._last
