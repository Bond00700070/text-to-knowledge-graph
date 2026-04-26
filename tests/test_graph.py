"""Graph data-model tests."""
from __future__ import annotations

from kgbuilder.canonicalize import Canonicalizer
from kgbuilder.extract import Triple
from kgbuilder.graph import Graph


def _t(s, p, o, ev="", ci=0):
    return Triple(subject=s, predicate=p, object=o, evidence=ev, chunk_index=ci)


def test_add_triple_creates_nodes_and_edge():
    g = Graph()
    g.add_triple(_t("Alice", "knows", "Bob"))
    assert {n.id for n in g.nodes} == {"Alice", "Bob"}
    assert len(g.edges) == 1
    assert g.edges[0].source == "Alice"
    assert g.edges[0].target == "Bob"
    assert g.edges[0].predicate == "knows"


def test_repeat_triple_is_idempotent_but_increments_weight():
    g = Graph()
    g.add_triple(_t("Alice", "knows", "Bob", ev="quote one"))
    g.add_triple(_t("Alice", "knows", "Bob", ev="quote two"))
    assert len(g.edges) == 1
    e = g.edges[0]
    assert e.weight == 2
    assert e.evidence == ["quote one", "quote two"]


def test_canonicalization_merges_aliases():
    canon = Canonicalizer(mode="rules", aliases={
        "United States": ["USA", "America"],
    })
    g = Graph(canonicalizer=canon)
    g.add_triple(_t("Albert Einstein", "born_in", "USA"))
    g.add_triple(_t("Marie Curie", "lived_in", "America"))
    # Both objects should fold into "United States".
    ids = {n.id for n in g.nodes}
    assert "United States" in ids
    assert "USA" not in ids
    assert "America" not in ids
    us = next(n for n in g.nodes if n.id == "United States")
    assert {"USA", "America"} <= us.aliases
    assert us.mention_count == 2


def test_inferred_edge_keeps_inferred_until_explicit_arrives():
    g = Graph()
    g.add_inferred("a", "b", "is_a")
    assert g.edges[0].inferred is True
    g.add_triple(_t("a", "is_a", "b"))
    assert g.edges[0].inferred is False  # promoted to explicit


def test_to_dict_shape():
    g = Graph()
    g.add_triple(_t("A", "rel", "B", ev="quote"))
    g.add_inferred("B", "C", "inferred_rel")
    d = g.to_dict()
    assert {n["id"] for n in d["nodes"]} == {"A", "B", "C"}
    assert any(e["inferred"] for e in d["edges"])
    assert any(e["evidence"] == ["quote"] for e in d["edges"])
