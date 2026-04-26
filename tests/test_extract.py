"""Triple extractor tests with a stub LLM."""
from __future__ import annotations

from kgbuilder.chunk import Chunk
from kgbuilder.extract import Triple, extract_chunk, extract_text
from kgbuilder.llm import StubClient


def test_extract_chunk_validates_and_normalises():
    client = StubClient(responses=[{
        "triples": [
            {"subject": " Alice ",  "predicate": "Knows", "object": "Bob",
             "evidence": "Alice knows Bob"},
            # Missing fields → dropped
            {"subject": "x", "predicate": "", "object": "y"},
            # Way too long → dropped
            {"subject": "x" * 300, "predicate": "p", "object": "y"},
            {"subject": "Alice", "predicate": "born in",
             "object": "USA", "evidence": "..."},
        ]
    }])
    out = extract_chunk(client, Chunk(0, "Alice knows Bob and was born in USA."),
                         max_triples=10)
    assert len(out) == 2
    assert out[0].subject == "Alice"
    assert out[0].predicate == "knows"      # lowercased
    assert out[1].predicate == "born_in"    # spaces → underscore


def test_extract_chunk_caps_count():
    client = StubClient(responses=[{
        "triples": [
            {"subject": "a", "predicate": "p", "object": str(i)}
            for i in range(20)
        ]
    }])
    out = extract_chunk(client, Chunk(0, "x"), max_triples=5)
    assert len(out) == 5


def test_extract_chunk_handles_bad_json_gracefully():
    class _Boom:
        name = "boom"
        def chat_json(self, system, user):
            from kgbuilder.llm import LLMError
            raise LLMError("fake")
    out = extract_chunk(_Boom(), Chunk(0, "x"), max_triples=5)
    assert out == []


def test_extract_text_iterates_chunks():
    client = StubClient(responses=[
        {"triples": [{"subject": "A", "predicate": "p", "object": "B"}]},
        {"triples": [{"subject": "B", "predicate": "p", "object": "C"}]},
    ])
    chunks = [Chunk(0, "first"), Chunk(1, "second")]
    seen = []

    def progress(idx, total, n):
        seen.append((idx, total, n))

    out = extract_text(client, chunks, max_triples_per_chunk=10,
                        progress=progress)
    assert [t.subject for t in out] == ["A", "B"]
    assert seen == [(0, 2, 1), (1, 2, 1)]
    # Each chunk index propagated.
    assert out[0].chunk_index == 0
    assert out[1].chunk_index == 1


def test_extract_chunk_dropped_when_triples_not_a_list():
    client = StubClient(responses=[{"triples": {"oops": "dict"}}])
    assert extract_chunk(client, Chunk(0, "x")) == []
