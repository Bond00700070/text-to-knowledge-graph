"""End-to-end build orchestrator: text → graph → HTML."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .canonicalize import from_config as canon_from_config
from .chunk import split_chunks
from .config import Config
from .extract import extract_text
from .graph import Graph
from .infer import llm_infer, transitive_closure
from .llm import LLMClient, make_client
from .render import write_html


log = logging.getLogger(__name__)


@dataclass
class BuildResult:
    graph: Graph
    triples_extracted: int
    transitive_added: int
    llm_inferred: int
    output_path: Optional[Path] = None


def build_graph(text: str, *, cfg: Config,
                client: Optional[LLMClient] = None,
                output_path: Optional[Path] = None,
                progress=None) -> BuildResult:
    """Run the full extraction → canonicalize → infer → render pipeline."""
    client = client or make_client(cfg)
    chunks = split_chunks(
        text, max_chars=cfg.extract.chunk_chars,
        overlap=cfg.extract.chunk_overlap,
    )
    log.info("split into %d chunks", len(chunks))

    triples = extract_text(
        client, chunks,
        max_triples_per_chunk=cfg.extract.max_triples_per_chunk,
        progress=progress,
    )
    log.info("extracted %d triples", len(triples))

    canon = canon_from_config(cfg)
    graph = Graph(canonicalizer=canon)
    graph.add_triples(triples)

    transitive_added = transitive_closure(graph)
    log.info("transitive closure added %d edges", transitive_added)

    llm_inferred_count = 0
    if cfg.infer.enabled:
        suggestions = llm_infer(graph, client,
                                  max_edges=cfg.infer.max_inferred_edges)
        llm_inferred_count = len(suggestions)
        log.info("llm inferred %d edges", llm_inferred_count)

    out = output_path
    if out is not None:
        write_html(graph, out, title=cfg.render.title,
                   vis_source=cfg.render.vis_source,
                   physics=cfg.render.physics)

    return BuildResult(
        graph=graph,
        triples_extracted=len(triples),
        transitive_added=transitive_added,
        llm_inferred=llm_inferred_count,
        output_path=out,
    )
