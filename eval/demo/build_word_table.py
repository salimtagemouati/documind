"""Compute backend/app/services/word_vectors.npz with an embedding model that runs on this computer.

    backend/.venv/bin/python eval/demo/build_word_table.py words.txt      # needs LM Studio, about 6 minutes

words.txt has one word per line. The committed table used the single-token words of the Qwen3.5 vocabulary that the
macOS spelling checker accepts as English or French. The model is Qwen3-Embedding-0.6B (Apache 2.0).
"""
import json
import sys
import unicodedata
import urllib.request
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parents[2] / "backend/app/services/word_vectors.npz"
URL, MODEL, SIZE = "http://127.0.0.1:1234/v1/embeddings", "text-embedding-qwen3-embedding-0.6b", 96


def embed(words: list[str]) -> list[list[float]]:
    body = json.dumps({"model": MODEL, "input": words}).encode()
    with urllib.request.urlopen(urllib.request.Request(URL, body, {"content-type": "application/json"}), timeout=120) as reply:
        return [item["embedding"] for item in json.load(reply)["data"]]


def fold(word: str) -> str:
    plain = unicodedata.normalize("NFD", word.lower().replace("œ", "oe"))
    return "".join(letter for letter in plain if not unicodedata.combining(letter))


def shorten(words: list[str], full: np.ndarray) -> tuple[list[str], np.ndarray]:
    """The main directions only, in whole numbers, one row per word without its accents."""
    full = full / np.linalg.norm(full, axis=1, keepdims=True)
    full = full - full.mean(axis=0)
    _, _, axes = np.linalg.svd(full[::3], full_matrices=False)
    short = full @ axes[:SIZE].T
    short = short / np.linalg.norm(short, axis=1, keepdims=True)
    merged: dict[str, np.ndarray] = {}
    for word, row in zip(words, short):
        merged[fold(word)] = merged.get(fold(word), 0) + row
    rows = np.stack([row / np.linalg.norm(row) for row in merged.values()])
    return list(merged), np.round(rows * 127 / np.abs(rows).max()).astype(np.int8)


def save(words: list[str], full: np.ndarray) -> None:
    kept, rows = shorten(words, full)
    np.savez_compressed(OUT, words=np.array("\n".join(kept)), vectors=rows)
    print(f"{len(kept)} words, {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    listed = Path(sys.argv[1]).read_text().split()
    save(listed, np.array([row for i in range(0, len(listed), 128) for row in embed(listed[i:i + 128])], dtype=np.float64))
