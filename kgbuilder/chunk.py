"""Paragraph-aware chunker.

Splits long text into chunks that respect paragraph boundaries and stay
under `max_chars`. Each chunk gets a deterministic 0-based index.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List


_PARA_SPLIT = re.compile(r"\n\s*\n", re.UNICODE)


@dataclass(frozen=True)
class Chunk:
    index: int
    text: str


def split_chunks(text: str, *, max_chars: int = 4000,
                 overlap: int = 200) -> List[Chunk]:
    """Greedy paragraph-pack into chunks ≤ max_chars."""
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap < 0:
        raise ValueError("overlap must be >= 0")
    # Silently clamp overlap so callers don't have to coordinate the two.
    if overlap >= max_chars:
        overlap = max(0, max_chars - 1)

    paragraphs = [p.strip() for p in _PARA_SPLIT.split(text or "") if p.strip()]
    chunks: list[Chunk] = []
    cur: list[str] = []
    cur_len = 0
    idx = 0
    for para in paragraphs:
        # If a single paragraph is too big, hard-split it on word boundaries.
        if len(para) > max_chars:
            if cur:
                chunks.append(Chunk(idx, "\n\n".join(cur)))
                idx += 1
                cur, cur_len = _carry_over(cur, overlap)
            for piece in _hard_split(para, max_chars):
                if cur and cur_len + 2 + len(piece) > max_chars:
                    chunks.append(Chunk(idx, "\n\n".join(cur)))
                    idx += 1
                    cur, cur_len = _carry_over(cur, overlap)
                cur.append(piece)
                cur_len += (2 if cur_len else 0) + len(piece)
            continue
        # +2 for the "\n\n" join.
        if cur and cur_len + 2 + len(para) > max_chars:
            chunks.append(Chunk(idx, "\n\n".join(cur)))
            idx += 1
            cur, cur_len = _carry_over(cur, overlap)
        cur.append(para)
        cur_len += (2 if cur_len else 0) + len(para)
    if cur:
        chunks.append(Chunk(idx, "\n\n".join(cur)))
    return chunks


def _carry_over(cur: List[str], overlap: int) -> tuple[List[str], int]:
    if overlap <= 0 or not cur:
        return [], 0
    # Carry the last paragraph (or its tail) up to `overlap` chars.
    tail = cur[-1]
    if len(tail) > overlap:
        tail = tail[-overlap:]
    return [tail], len(tail)


def _hard_split(text: str, max_chars: int) -> List[str]:
    out: list[str] = []
    while len(text) > max_chars:
        cut = text.rfind(" ", 0, max_chars)
        if cut <= 0:
            cut = max_chars
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        out.append(text)
    return out
