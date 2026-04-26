"""kgbuilder CLI — `kgbuilder build input.txt -o graph.html [--config c.toml]`."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional

from .build import build_graph
from .config import ConfigError, load_config


def main(argv: Optional[list[str]] = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s | %(message)s",
    )
    p = _build_parser()
    args = p.parse_args(argv)
    if args.cmd == "build":
        return _cmd_build(args)
    p.print_help()
    return 2


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kgbuilder")
    sub = p.add_subparsers(dest="cmd")
    b = sub.add_parser("build", help="extract a knowledge graph from a text file")
    b.add_argument("input", type=Path,
                    help="path to a .txt / .md / unstructured text file")
    b.add_argument("-o", "--output", type=Path, default=Path("graph.html"))
    b.add_argument("-c", "--config", type=Path, default=None,
                    help="optional TOML config")
    b.add_argument("--no-infer", action="store_true",
                    help="disable LLM inference (transitive closure still runs)")
    return p


def _cmd_build(args) -> int:
    try:
        cfg = load_config(args.config)
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2
    if args.no_infer:
        cfg.infer.enabled = False
    if not args.input.exists():
        print(f"input not found: {args.input}", file=sys.stderr)
        return 1
    text = args.input.read_text(encoding="utf-8", errors="replace")
    print(f"reading {len(text):,} chars from {args.input}")

    def progress(idx, total, n_triples):
        print(f"  chunk {idx + 1}/{total}: {n_triples} triples", flush=True)

    result = build_graph(text, cfg=cfg, output_path=args.output,
                          progress=progress)
    print(f"wrote {args.output}")
    print(f"  triples extracted: {result.triples_extracted}")
    print(f"  transitive edges:  {result.transitive_added}")
    print(f"  llm-inferred:      {result.llm_inferred}")
    print(f"  nodes / edges:     {len(result.graph.nodes)} / "
          f"{len(result.graph.edges)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
