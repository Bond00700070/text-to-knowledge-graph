"""Inference layer.

Two kinds of inferred edges:

  1. **Transitive closure** — deterministic, no LLM. For predicates we
     know to be transitive (`is_a`, `part_of`, `same_as`, `subclass_of`,
     `located_in`), if `(a, p, b)` and `(b, p, c)` are both in the graph
     we add `(a, p, c)` marked inferred.

  2. **LLM-suggested edges** — optional. Asks the model "given these
     entities and existing edges, what other well-supported edges are
     reasonable?" Each suggestion goes through the same validation as
     extracted triples and gets `inferred = True`.

The LLM step is opt-in via config.infer.enabled, so all tests can run
deterministically without it.
"""
from __future__ import annotations

import json
import logging
from typing import List, Optional, Set, Tuple

from .extract import Triple, _validate_triple
from .graph import Graph
from .llm import LLMClient, LLMError


log = logging.getLogger(__name__)


TRANSITIVE_PREDICATES: Set[str] = {
    "is_a", "subclass_of", "part_of", "same_as", "located_in",
    "instance_of", "type_of",
}


def transitive_closure(graph: Graph) -> int:
    """Add inferred edges for known-transitive predicates. Returns count."""
    added = 0
    for predicate in TRANSITIVE_PREDICATES:
        # adjacency for this predicate only
        adj: dict[str, Set[str]] = {}
        for e in graph.edges_by_predicate(predicate):
            adj.setdefault(e.source, set()).add(e.target)
        # iterate to fixed point
        changed = True
        while changed:
            changed = False
            for src, targets in list(adj.items()):
                expand: Set[str] = set()
                for t in list(targets):
                    expand |= adj.get(t, set())
                # don't add self loops; don't duplicate existing
                new = expand - targets - {src}
                for t in new:
                    targets.add(t)
                    graph.add_inferred(src, t, predicate)
                    added += 1
                    changed = True
    return added


INFER_SYSTEM_PROMPT = """\
You are a knowledge-graph reasoner. You are given a list of entities
and a list of currently-known triples. Suggest additional triples that
are well-supported by the existing triples (transitive, symmetric, or
clearly implied relations only — do NOT introduce new external
knowledge). Each suggestion should reuse existing entity names and
predicates where possible.

Return ONLY a JSON object:
{
  "triples": [
    {"subject": "...", "predicate": "...", "object": "...",
     "evidence": "<short justification referring to existing triples>"}
  ]
}
"""


def llm_infer(graph: Graph, client: LLMClient, *,
              max_edges: int = 50) -> List[Triple]:
    if not graph.nodes:
        return []
    payload = {
        "entities": [n.id for n in graph.nodes][:200],
        "triples": [
            {"subject": e.source, "predicate": e.predicate,
             "object": e.target}
            for e in graph.edges if not e.inferred
        ][:200],
    }
    user = (
        f"Suggest up to {max_edges} additional well-supported triples.\n\n"
        + json.dumps(payload, ensure_ascii=False)
    )
    try:
        data = client.chat_json(INFER_SYSTEM_PROMPT, user)
    except LLMError as exc:
        log.warning("inference call failed: %s", exc)
        return []
    raw = data.get("triples") or []
    if not isinstance(raw, list):
        return []
    out: list[Triple] = []
    for r in raw:
        t = _validate_triple(r, chunk_index=-1)
        if t is not None:
            out.append(t)
        if len(out) >= max_edges:
            break
    # Add to graph as inferred.
    for t in out:
        graph.add_inferred(t.subject, t.object, t.predicate,
                            evidence=t.evidence)
    return out
