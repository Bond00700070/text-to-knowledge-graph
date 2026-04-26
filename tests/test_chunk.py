"""Chunker tests."""
from __future__ import annotations

import pytest

from kgbuilder.chunk import split_chunks


def test_single_paragraph_under_limit():
    chunks = split_chunks("hello world", max_chars=100)
    assert len(chunks) == 1
    assert chunks[0].text == "hello world"
    assert chunks[0].index == 0


def test_paragraph_boundary_respected():
    text = "para one is short.\n\npara two is also short."
    chunks = split_chunks(text, max_chars=25)
    # Each para is < 25 but together they would be over.
    assert len(chunks) == 2
    assert "para one" in chunks[0].text
    assert "para two" in chunks[1].text


def test_oversized_paragraph_is_hard_split():
    text = "x" * 1500
    chunks = split_chunks(text, max_chars=400, overlap=0)
    assert all(len(c.text) <= 400 for c in chunks)
    assert "".join(c.text for c in chunks).replace(" ", "") == text


def test_overlap_carries_tail():
    p1 = "alpha " * 100
    p2 = "beta " * 100
    text = p1.strip() + "\n\n" + p2.strip()
    chunks = split_chunks(text, max_chars=620, overlap=50)
    assert len(chunks) >= 2
    # The second chunk should include content carried from the first
    # before the new "beta" paragraph starts.
    second = chunks[1].text
    assert "alpha" in second
    assert second.index("alpha") < second.index("beta")


def test_indices_are_sequential():
    chunks = split_chunks(
        "\n\n".join(f"para {i}" for i in range(10)),
        max_chars=20,
    )
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_max_chars_must_be_positive():
    with pytest.raises(ValueError):
        split_chunks("x", max_chars=0)


def test_overlap_clamped_when_too_big():
    # When overlap >= max_chars the function silently clamps it.
    chunks = split_chunks("x", max_chars=100, overlap=200)
    assert len(chunks) == 1


def test_negative_overlap_rejected():
    with pytest.raises(ValueError):
        split_chunks("x", max_chars=100, overlap=-1)
