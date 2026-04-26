"""End-to-end build pipeline tests with a stub LLM."""
from __future__ import annotations

import json
import re

from kgbuilder.build import build_graph
from kgbuilder.config import Config
from kgbuilder.llm import StubClient


SAMPLE_TEXT = """\
Albert Einstein was a German-born theoretical physicist. He moved
to the U.S. in 1933, where he taught at Princeton.

The U.S. is a country in North America. Princeton is a town in the
United States.
"""


def _scripted_extract(text: str, *, target_lang=None, source_lang=None):
    """Pretend to be a model: return canned triples for any prompt."""
    return {
        "triples": [
            {"subject": "Albert Einstein", "predicate": "born_in",
             "object": "Germany", "evidence": "Einstein was German-born"},
            {"subject": "Albert Einstein", "predicate": "lived_in",
             "object": "USA",
             "evidence": "He moved to the U.S. in 1933"},
            {"subject": "Albert Einstein", "predicate": "worked_at",
             "object": "Princeton",
             "evidence": "taught at Princeton"},
            {"subject": "USA", "predicate": "located_in",
             "object": "North America", "evidence": "country in NA"},
            {"subject": "Princeton", "predicate": "located_in",
             "object": "United States",
             "evidence": "town in the United States"},
        ]
    }


def test_build_end_to_end(tmp_path):
    cfg = Config()
    cfg.canonicalize.aliases = {"United States": ["USA", "U.S."]}
    cfg.infer.enabled = False  # deterministic; transitive closure still runs.
    cfg.extract.chunk_chars = 200    # force a couple of chunks
    cfg.extract.chunk_overlap = 0

    # The stub returns the same canned response for every chunk; that's
    # fine because add_triple is idempotent.
    client = StubClient(script=lambda s, u: _scripted_extract(u))

    out = tmp_path / "graph.html"
    result = build_graph(SAMPLE_TEXT, cfg=cfg, client=client,
                          output_path=out)
    assert out.exists()
    html = out.read_text(encoding="utf-8")

    nodes = json.loads(re.search(r"const NODES = (\[.*?\]);", html,
                                  re.DOTALL).group(1))
    edges = json.loads(re.search(r"const EDGES = (\[.*?\]);", html,
                                  re.DOTALL).group(1))
    ids = {n["id"] for n in nodes}

    # Canonicalisation merged USA + U.S. into "United States".
    assert "United States" in ids
    assert "USA" not in ids
    assert "U.S." not in ids
    assert "Albert Einstein" in ids

    # Transitive closure: Princeton → United States → North America.
    assert any(
        e["source"] == "Princeton" and e["target"] == "North America"
        and e["inferred"] for e in edges
    )
    # Result counters are populated.
    assert result.transitive_added >= 1
    assert result.triples_extracted >= 5


def test_build_no_infer_disables_llm_call(tmp_path):
    cfg = Config()
    cfg.infer.enabled = False
    calls = []

    def script(s, u):
        calls.append(u)
        return {"triples": []}

    client = StubClient(script=script)
    build_graph("a paragraph.\n\nanother.", cfg=cfg, client=client,
                 output_path=tmp_path / "g.html")
    # Only chunk-extraction calls — no inference call.
    assert all("Suggest up to" not in c for c in calls)


def test_build_writes_no_file_when_output_is_none():
    cfg = Config()
    cfg.infer.enabled = False
    client = StubClient(script=lambda s, u: {"triples": []})
    result = build_graph("hello", cfg=cfg, client=client, output_path=None)
    assert result.output_path is None
