"""How alike two texts are, by the words they share and how rare those words are. After AIHawk's title ranking (MIT)."""
from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache

STOP = set(
    "the and for with you your our are will from that this have has was were can not all any but its their they them who how what when where which while into over under more most other such than then there these those "
    "about after also been being both each few her him his just may must only own per same she should some too very would could does did doing done get got use used using via work working works job role team teams "
    "company including include includes etc across within strong good great best new years year experience skills ability knowledge understanding based well make like need needs help join looking required requirements "
    "preferred responsibilities qualifications candidate candidates opportunity environment business people day time full part one two three high level key plus support across provide ensure build building develop".split()
)
WORD = re.compile(r"[a-z][a-z0-9+#.]*[a-z0-9+#]")


@lru_cache(maxsize=4096)
def terms(text: str) -> tuple[tuple[str, int], ...]:
    out: Counter[str] = Counter()
    for word in WORD.findall(text.lower()):
        if len(word) > 2 and word not in STOP:
            # A light trim, so that 'attacks' meets 'attack' and 'detecting' meets 'detect'.
            out[re.sub(r"(?<=[a-z]{4})(?:ing|ed|es|s)$", "", word)] += 1
    return tuple(out.items())


class Corpus:
    """Word rarity, learnt from the texts at hand."""

    def __init__(self, texts: list[str]):
        self.count = max(1, len(texts))
        seen: Counter[str] = Counter()
        for text in texts:
            seen.update(word for word, _ in terms(text))
        self.seen = seen

    def rarity(self, word: str) -> float:
        return math.log((1 + self.count) / (1 + self.seen[word])) + 1

    def vector(self, text: str) -> dict[str, float]:
        weights = {word: (1 + math.log(times)) * self.rarity(word) for word, times in terms(text)}
        size = math.sqrt(sum(w * w for w in weights.values())) or 1
        return {word: w / size for word, w in weights.items()}

    def alike(self, a: dict[str, float], b: dict[str, float]) -> float:
        small, big = (a, b) if len(a) < len(b) else (b, a)
        return sum(weight * big.get(word, 0.0) for word, weight in small.items())
