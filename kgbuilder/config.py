"""TOML config schema for kgbuilder."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

if sys.version_info >= (3, 11):
    import tomllib  # type: ignore
else:
    import tomli as tomllib  # type: ignore


VALID_PROVIDERS = ("openai", "ollama", "xai")
VALID_CANON_MODES = ("rules", "llm", "off")


class ConfigError(ValueError):
    pass


@dataclass
class LLMConfig:
    provider: str = "ollama"
    model: str = "llama3.1:8b"
    base_url: Optional[str] = None
    api_key_env: str = "OPENAI_API_KEY"
    temperature: float = 0.0
    timeout: float = 120.0


@dataclass
class ExtractConfig:
    chunk_chars: int = 4000
    chunk_overlap: int = 200
    max_triples_per_chunk: int = 30


@dataclass
class CanonicalizeConfig:
    mode: str = "rules"
    aliases: Dict[str, List[str]] = field(default_factory=dict)


@dataclass
class InferConfig:
    enabled: bool = True
    max_inferred_edges: int = 50


@dataclass
class RenderConfig:
    vis_source: str = (
        "https://unpkg.com/vis-network@9.1.9/standalone/umd/vis-network.min.js"
    )
    physics: bool = True
    title: str = "knowledge graph"


@dataclass
class Config:
    llm: LLMConfig = field(default_factory=LLMConfig)
    extract: ExtractConfig = field(default_factory=ExtractConfig)
    canonicalize: CanonicalizeConfig = field(default_factory=CanonicalizeConfig)
    infer: InferConfig = field(default_factory=InferConfig)
    render: RenderConfig = field(default_factory=RenderConfig)

    def api_key(self) -> Optional[str]:
        if not self.llm.api_key_env:
            return None
        v = os.environ.get(self.llm.api_key_env)
        return v or None


def load_config(path: Optional[Path] = None) -> Config:
    """Load a Config from a TOML file (or return defaults)."""
    if path is None:
        return Config()
    p = Path(path)
    if not p.exists():
        raise ConfigError(f"config file not found: {p}")
    raw = tomllib.loads(p.read_text(encoding="utf-8"))
    return _from_dict(raw)


def _from_dict(raw: dict) -> Config:
    cfg = Config()

    if "llm" in raw:
        llm = raw["llm"]
        if "provider" in llm:
            if llm["provider"] not in VALID_PROVIDERS:
                raise ConfigError(
                    f"llm.provider must be one of {VALID_PROVIDERS}, "
                    f"got {llm['provider']!r}")
            cfg.llm.provider = llm["provider"]
            if cfg.llm.provider == "xai":
                # Grok (xAI) speaks the OpenAI chat-completions schema,
                # so it reuses OpenAIClient with a different base URL.
                cfg.llm.base_url = cfg.llm.base_url or "https://api.x.ai/v1"
                if llm.get("api_key_env") is None:
                    cfg.llm.api_key_env = "XAI_API_KEY"
        for k in ("model", "base_url", "api_key_env"):
            if k in llm:
                setattr(cfg.llm, k, llm[k])
        if "temperature" in llm:
            cfg.llm.temperature = float(llm["temperature"])
        if "timeout" in llm:
            cfg.llm.timeout = float(llm["timeout"])

    if "extract" in raw:
        ex = raw["extract"]
        for k in ("chunk_chars", "chunk_overlap", "max_triples_per_chunk"):
            if k in ex:
                setattr(cfg.extract, k, int(ex[k]))

    if "canonicalize" in raw:
        cn = raw["canonicalize"]
        if "mode" in cn:
            if cn["mode"] not in VALID_CANON_MODES:
                raise ConfigError(
                    f"canonicalize.mode must be one of {VALID_CANON_MODES}, "
                    f"got {cn['mode']!r}")
            cfg.canonicalize.mode = cn["mode"]
        # Aliases can come from a sub-table or a plain dict.
        aliases = cn.get("aliases", {})
        if not isinstance(aliases, dict):
            raise ConfigError("canonicalize.aliases must be a table")
        for canon, syns in aliases.items():
            if not isinstance(syns, list) or not all(isinstance(s, str) for s in syns):
                raise ConfigError(
                    f"canonicalize.aliases[{canon!r}] must be a list of strings")
            cfg.canonicalize.aliases[canon] = list(syns)

    if "infer" in raw:
        inf = raw["infer"]
        if "enabled" in inf:
            cfg.infer.enabled = bool(inf["enabled"])
        if "max_inferred_edges" in inf:
            cfg.infer.max_inferred_edges = int(inf["max_inferred_edges"])

    if "render" in raw:
        rn = raw["render"]
        for k in ("vis_source", "title"):
            if k in rn:
                setattr(cfg.render, k, rn[k])
        if "physics" in rn:
            cfg.render.physics = bool(rn["physics"])

    return cfg
