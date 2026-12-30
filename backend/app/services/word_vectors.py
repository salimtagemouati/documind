"""How close two English or French words are in meaning, from a fixed table.

`word_vectors.npz` holds one short vector for each of about 22,000 words. It was computed once with an
open embedding model (`eval/demo/build_word_table.py`). Reading it runs no model and calls no service.
"""
from functools import lru_cache
from pathlib import Path

import numpy as np

TABLE = Path(__file__).with_name("word_vectors.npz")
_ENDINGS = ("", "s", "x", "es", "ed", "d", "ing", "ly")


@lru_cache(maxsize=1)
def _table() -> tuple[dict[str, int], np.ndarray]:
    with np.load(TABLE, allow_pickle=False) as data:
        words, vectors = str(data["words"]).split("\n"), data["vectors"].astype(np.float32)
    # The last row stands for a word that is not in the table: close to nothing.
    vectors = np.vstack([vectors / np.linalg.norm(vectors, axis=1, keepdims=True), np.zeros(vectors.shape[1], np.float32)])
    return {word: row for row, word in enumerate(words)}, vectors


def _row(word: str) -> int:
    rows, vectors = _table()
    for ending in _ENDINGS:
        base = word.removesuffix(ending)
        if word.endswith(ending) and (not ending or len(base) > 2) and base in rows:
            return rows[base]
    return len(vectors) - 1


def vectors(words: list[str]) -> np.ndarray:
    """One row per word, already without accents and in lower case. Zeros for a word the table lacks."""
    return _table()[1][[_row(word) for word in words]]
