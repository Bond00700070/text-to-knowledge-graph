"""Graph data model: nodes + edges with provenance.

Adding a triple is idempotent and merges aliases into the existing
node.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .canonicalize import Canonicalizer
from .extract import Triple


@dataclass
class Node:
    id: str             # canonical name, used as the visible label too
    aliases: Set[str] = field(default_factory=set)
    mention_count: int = 0


@dataclass
class Edge:
    source: str
    target: str
    predicate: str
    evidence: List[str] = field(default_factory=list)
    inferred: bool = False
    weight: int = 1


class Graph:
    def __init__(self, canonicalizer: Optional[Canonicalizer] = None):
        self.canon = canonicalizer or Canonicalizer(mode="off")
        self._nodes: dict[str, Node] = {}
        # (source, target, predicate) → Edge
        self._edges: dict[tuple[str, str, str], Edge] = {}

    # ---- nodes -------------------------------------------------------

    def add_node(self, name: str) -> Node:
        canonical = self.canon.canonical(name)
        node = self._nodes.get(canonical)
        if node is None:
            node = Node(id=canonical)
            self._nodes[canonical] = node
        if name != canonical:
            node.aliases.add(name)
        node.mention_count += 1
        return node

    @property
    def nodes(self) -> List[Node]:
        return list(self._nodes.values())

    @property
    def edges(self) -> List[Edge]:
        return list(self._edges.values())

    # ---- edges -------------------------------------------------------

    def add_triple(self, t: Triple) -> Edge:
        s = self.add_node(t.subject).id
        o = self.add_node(t.object).id
        return self._add_edge(s, o, t.predicate, evidence=t.evidence,
                               inferred=False)

    def add_inferred(self, source: str, target: str, predicate: str,
                     *, evidence: str = "") -> Edge:
        s = self.add_node(source).id
        o = self.add_node(target).id
        return self._add_edge(s, o, predicate, evidence=evidence,
                               inferred=True)

    def _add_edge(self, source: str, target: str, predicate: str, *,
                  evidence: str, inferred: bool) -> Edge:
        key = (source, target, predicate)
        edge = self._edges.get(key)
        if edge is None:
            edge = Edge(source=source, target=target, predicate=predicate,
                        evidence=[], inferred=inferred)
            self._edges[key] = edge
        else:
            # Once any non-inferred evidence supports an edge, it's no
            # longer "inferred only".
            if not inferred:
                edge.inferred = False
            edge.weight += 1
        if evidence and evidence not in edge.evidence:
            edge.evidence.append(evidence)
        return edge

    # ---- queries -----------------------------------------------------

    def edges_by_predicate(self, predicate: str) -> List[Edge]:
        return [e for e in self._edges.values() if e.predicate == predicate]

    def neighbours(self, node_id: str) -> List[str]:
        out: list[str] = []
        for (s, t, _p), _e in self._edges.items():
            if s == node_id:
                out.append(t)
            elif t == node_id:
                out.append(s)
        return out

    # ---- bulk --------------------------------------------------------

    def add_triples(self, triples: Iterable[Triple]) -> None:
        for t in triples:
            self.add_triple(t)

    def to_dict(self) -> dict:
        return {
            "nodes": [
                {"id": n.id, "label": n.id,
                 "aliases": sorted(n.aliases),
                 "mentions": n.mention_count}
                for n in self.nodes
            ],
            "edges": [
                {"source": e.source, "target": e.target,
                 "predicate": e.predicate,
                 "evidence": e.evidence, "inferred": e.inferred,
                 "weight": e.weight}
                for e in self.edges
            ],
        }
