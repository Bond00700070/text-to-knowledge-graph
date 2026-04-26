"""LLM-driven triple extraction.

Each chunk is sent through a JSON-only chat call and the response is
validated. Malformed entries are dropped (logged), and `evidence` is
truncated to a reasonable length.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List

from .chunk import Chunk
from .llm import LLMClient, LLMError


log = logging.getLogger(__name__)


SYSTEM_PROMPT = """\
You are a precise knowledge-graph extractor. Your task is to read a
passage of text and extract subject-predicate-object triples that
encode the key concepts and their relationships.

Return ONLY a JSON object of the form:
{
  "triples": [
    {
      "subject": "<entity name>",
      "predicate": "<relation in snake_case, e.g. born_in, founded, is_a>",
      "object":  "<entity name OR a short value>",
      "evidence": "<the exact phrase from the text that supports it>"
    }
  ]
}

Rules:
- Use canonical entity names (e.g. "Albert Einstein", "United States").
- Predicates are short, snake_case, and reusable. Prefer existing labels
  over inventing new ones.
- Subjects and objects are 1–6 words each.
- Each evidence quote must be ≤ 200 characters and copied verbatim.
- Do NOT add commentary or markdown — just the JSON object.
- If the passage has no extractable knowledge, return {"triples": []}.
"""


@dataclass(frozen=True)
class Triple:
    subject: str
    predicate: str
    object: str
    evidence: str
    chunk_index: int


def _norm(s: str) -> str:
    return " ".join((s or "").split())


def _validate_triple(raw: object, chunk_index: int) -> Triple | None:
    if not isinstance(raw, dict):
        return None
    subj = _norm(str(raw.get("subject", "")))
    pred = _norm(str(raw.get("predicate", ""))).lower().replace(" ", "_")
    obj = _norm(str(raw.get("object", "")))
    ev = _norm(str(raw.get("evidence", "")))[:240]
    if not subj or not pred or not obj:
        return None
    if len(subj) > 200 or len(obj) > 200 or len(pred) > 80:
        return None
    return Triple(subject=subj, predicate=pred, object=obj, evidence=ev,
                   chunk_index=chunk_index)


def extract_chunk(client: LLMClient, chunk: Chunk, *,
                  max_triples: int = 30) -> List[Triple]:
    user = f"Extract up to {max_triples} triples from the following passage.\n\n---\n{chunk.text}\n---"
    try:
        data = client.chat_json(SYSTEM_PROMPT, user)
    except LLMError as exc:
        log.warning("chunk %d extraction failed: %s", chunk.index, exc)
        return []
    raw_triples = data.get("triples") or []
    if not isinstance(raw_triples, list):
        log.warning("chunk %d: 'triples' is not a list", chunk.index)
        return []
    out: list[Triple] = []
    for r in raw_triples:
        t = _validate_triple(r, chunk.index)
        if t is not None:
            out.append(t)
        if len(out) >= max_triples:
            break
    return out


def extract_text(client: LLMClient, chunks: List[Chunk], *,
                 max_triples_per_chunk: int = 30,
                 progress=None) -> List[Triple]:
    out: list[Triple] = []
    for c in chunks:
        triples = extract_chunk(client, c, max_triples=max_triples_per_chunk)
        out.extend(triples)
        if progress is not None:
            progress(c.index, len(chunks), len(triples))
    return out
