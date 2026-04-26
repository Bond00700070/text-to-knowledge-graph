"""Entity canonicalization.

Resolves surface forms (e.g. "USA", "U.S.", "the United States") to a
single canonical entity name. Two strategies:

  - rules (default, deterministic): normalises whitespace + punctuation,
    folds acronyms (U.S. → US), applies an explicit alias map.
  - off: passes everything through unchanged.

`llm` mode is plumbed but kept opt-in — left as a hook so we can run a
clustering pass on the long tail of names without hurting test
determinism.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional


_ACRONYM_DOTS = re.compile(r"\b(?:[A-Za-z]\.){2,}")
_PUNCT = re.compile(r"[^\w\s-]", re.UNICODE)
_WS = re.compile(r"\s+", re.UNICODE)
_ARTICLE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)


def _strip_acronym_dots(s: str) -> str:
    def repl(m: re.Match) -> str:
        return m.group(0).replace(".", "")
    return _ACRONYM_DOTS.sub(repl, s)


def normalise(s: str) -> str:
    """Aggressive lowercase normalisation used as a clustering key."""
    s = unicodedata.normalize("NFKC", s).strip()
    s = _strip_acronym_dots(s)
    s = _ARTICLE.sub("", s)
    s = _PUNCT.sub(" ", s)
    s = _WS.sub(" ", s).strip().lower()
    return s


@dataclass
class Canonicalizer:
    """Maps surface form → canonical name."""
    mode: str = "rules"
    aliases: Mapping[str, List[str]] = None  # canonical → list of variants

    def __post_init__(self) -> None:
        # Build a normalised lookup table.
        self._table: dict[str, str] = {}
        self._first_seen: dict[str, str] = {}
        if self.aliases:
            for canonical, variants in self.aliases.items():
                key = normalise(canonical)
                self._table[key] = canonical
                for v in variants:
                    self._table[normalise(v)] = canonical

    def canonical(self, name: str) -> str:
        if self.mode == "off":
            return name.strip()
        key = normalise(name)
        if not key:
            return name.strip()
        if key in self._table:
            return self._table[key]
        if key in self._first_seen:
            return self._first_seen[key]
        # First time we see this normalised form — pick the cleanest
        # surface form (the one passed in, stripped of leading article).
        clean = _ARTICLE.sub("", name.strip())
        self._first_seen[key] = clean
        return clean

    def unify(self, names: Iterable[str]) -> Dict[str, str]:
        return {n: self.canonical(n) for n in names}


def from_config(cfg) -> Canonicalizer:
    return Canonicalizer(mode=cfg.canonicalize.mode,
                          aliases=cfg.canonicalize.aliases)
