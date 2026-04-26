"""Inference (transitive closure + LLM-suggested) tests."""
from __future__ import annotations

from kgbuilder.extract import Triple
from kgbuilder.graph import Graph
from kgbuilder.infer import llm_infer, transitive_closure
from kgbuilder.llm import StubClient


def _t(s, p, o):
    return Triple(s, p, o, evidence="", chunk_index=0)


def test_transitive_is_a():
    g = Graph()
    g.add_triple(_t("Sparrow", "is_a", "Bird"))
    g.add_triple(_t("Bird", "is_a", "Animal"))
    added = transitive_closure(g)
    assert added == 1
    targets = {(e.source, e.target, e.predicate, e.inferred)
               for e in g.edges}
    assert ("Sparrow", "Animal", "is_a", True) in targets


def test_transitive_part_of():
    g = Graph()
    g.add_triple(_t("Engine", "part_of", "Car"))
    g.add_triple(_t("Car", "part_of", "Fleet"))
    transitive_closure(g)
    assert any(e.source == "Engine" and e.target == "Fleet"
               and e.inferred for e in g.edges)


def test_transitive_does_not_apply_to_non_transitive_predicate():
    g = Graph()
    g.add_triple(_t("Alice", "knows", "Bob"))
    g.add_triple(_t("Bob", "knows", "Charlie"))
    transitive_closure(g)
    # 'knows' is NOT transitive, so no Alice→Charlie edge.
    assert not any(e.source == "Alice" and e.target == "Charlie"
                   for e in g.edges)


def test_transitive_no_self_loops():
    g = Graph()
    g.add_triple(_t("X", "is_a", "Y"))
    g.add_triple(_t("Y", "is_a", "X"))
    transitive_closure(g)
    assert not any(e.source == e.target for e in g.edges)


def test_llm_infer_adds_marked_edges():
    g = Graph()
    g.add_triple(_t("Alice", "knows", "Bob"))
    g.add_triple(_t("Bob", "knows", "Charlie"))
    client = StubClient(responses=[{
        "triples": [
            {"subject": "Alice", "predicate": "acquainted_with",
             "object": "Charlie", "evidence": "via Bob"},
        ]
    }])
    out = llm_infer(g, client, max_edges=10)
    assert len(out) == 1
    edge = next(e for e in g.edges
                if e.source == "Alice" and e.target == "Charlie")
    assert edge.inferred is True


def test_llm_infer_caps_edges():
    g = Graph()
    g.add_triple(_t("A", "knows", "B"))
    client = StubClient(responses=[{
        "triples": [
            {"subject": "A", "predicate": "p", "object": str(i)}
            for i in range(20)
        ]
    }])
    out = llm_infer(g, client, max_edges=3)
    assert len(out) == 3


def test_llm_infer_returns_empty_when_graph_empty():
    g = Graph()
    out = llm_infer(g, StubClient(responses=[{"triples": []}]),
                     max_edges=10)
    assert out == []
