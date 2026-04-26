"""Canonicalization tests."""
from __future__ import annotations

from kgbuilder.canonicalize import Canonicalizer, normalise


def test_normalise_strips_punct_and_lowercases():
    assert normalise("United States") == "united states"
    assert normalise("U.S.") == "us"
    assert normalise("the U.S.A.") == "usa"
    assert normalise("  Hello,  World!  ") == "hello world"


def test_alias_map_resolves_to_canonical():
    c = Canonicalizer(mode="rules", aliases={
        "United States": ["USA", "U.S.", "the US", "America"],
    })
    assert c.canonical("USA") == "United States"
    assert c.canonical("U.S.") == "United States"
    assert c.canonical("the US") == "United States"
    assert c.canonical("United States") == "United States"


def test_alias_map_handles_acronym_dots_in_input():
    c = Canonicalizer(mode="rules", aliases={"NASA": ["N.A.S.A."]})
    assert c.canonical("N.A.S.A.") == "NASA"
    assert c.canonical("nasa") == "NASA"


def test_first_seen_form_wins_for_unaliased_names():
    c = Canonicalizer(mode="rules", aliases={})
    a = c.canonical("Albert Einstein")
    assert a == "Albert Einstein"
    # Same normalised form → same canonical (preserves the first form).
    assert c.canonical("albert einstein") == "Albert Einstein"
    assert c.canonical("ALBERT EINSTEIN") == "Albert Einstein"


def test_off_mode_is_passthrough():
    c = Canonicalizer(mode="off", aliases={"X": ["Y"]})
    assert c.canonical("Y") == "Y"
    assert c.canonical("Z") == "Z"


def test_unify_returns_mapping():
    c = Canonicalizer(mode="rules", aliases={
        "United States": ["USA", "America"],
    })
    out = c.unify(["USA", "America", "France"])
    assert out["USA"] == "United States"
    assert out["America"] == "United States"
    assert out["France"] == "France"
