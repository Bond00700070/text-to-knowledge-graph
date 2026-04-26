"""HTML renderer smoke tests."""
from __future__ import annotations

import json
import re

from kgbuilder.canonicalize import Canonicalizer
from kgbuilder.extract import Triple
from kgbuilder.graph import Graph
from kgbuilder.render import render_graph, write_html


def _t(s, p, o, ev=""):
    return Triple(s, p, o, evidence=ev, chunk_index=0)


def test_render_contains_nodes_and_edges():
    canon = Canonicalizer(mode="rules", aliases={"United States": ["USA"]})
    g = Graph(canonicalizer=canon)
    g.add_triple(_t("Albert Einstein", "born_in", "Germany"))
    g.add_triple(_t("Albert Einstein", "lived_in", "USA",
                     ev="he moved to USA in 1933"))
    g.add_inferred("Germany", "Europe", "located_in")

    html = render_graph(g, title="demo",
                         vis_source="https://cdn.example/vis.js")

    assert "<title>demo</title>" in html
    assert "https://cdn.example/vis.js" in html
    # Nodes serialised.
    m = re.search(r"const NODES = (\[.*?\]);", html, re.DOTALL)
    assert m is not None
    nodes = json.loads(m.group(1))
    ids = {n["id"] for n in nodes}
    assert {"Albert Einstein", "Germany", "United States", "Europe"} <= ids
    # USA folded into United States; alias preserved.
    us = next(n for n in nodes if n["id"] == "United States")
    assert "USA" in us["aliases"]
    # Edges serialised, inferred flag preserved.
    m = re.search(r"const EDGES = (\[.*?\]);", html, re.DOTALL)
    edges = json.loads(m.group(1))
    assert any(e["source"] == "Germany" and e["target"] == "Europe"
               and e["inferred"] for e in edges)
    # Predicate colour table present.
    assert "PRED_COLOR" in html


def test_render_escapes_title_safely():
    g = Graph()
    g.add_triple(_t("a", "p", "b"))
    html = render_graph(g, title="<script>alert(1)</script>")
    assert "<title>&lt;script&gt;alert(1)&lt;/script&gt;</title>" in html


def test_render_physics_flag_in_options():
    g = Graph()
    g.add_triple(_t("a", "p", "b"))
    html_on = render_graph(g, physics=True)
    html_off = render_graph(g, physics=False)
    assert "PHYSICS = true" in html_on
    assert "PHYSICS = false" in html_off


def test_write_html_creates_file(tmp_path):
    g = Graph()
    g.add_triple(_t("a", "p", "b"))
    out = tmp_path / "g.html"
    write_html(g, out, title="x")
    contents = out.read_text(encoding="utf-8")
    assert "<title>x</title>" in contents
