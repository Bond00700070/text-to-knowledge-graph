"""Config TOML loader tests."""
from __future__ import annotations

import os

import pytest

from kgbuilder.config import Config, ConfigError, load_config


def test_defaults():
    cfg = Config()
    assert cfg.llm.provider == "ollama"
    assert cfg.extract.chunk_chars == 4000
    assert cfg.canonicalize.mode == "rules"
    assert cfg.infer.enabled is True


def test_load_full(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text("""
[llm]
provider = "openai"
model    = "gpt-4o-mini"
base_url = "http://lm:8000/v1"
api_key_env = "MYKEY"
temperature = 0.5

[extract]
chunk_chars = 1000
max_triples_per_chunk = 10

[canonicalize]
mode = "rules"
[canonicalize.aliases]
"United States" = ["USA", "U.S."]

[infer]
enabled = false
max_inferred_edges = 7

[render]
title = "demo"
physics = false
""", encoding="utf-8")
    cfg = load_config(p)
    assert cfg.llm.provider == "openai"
    assert cfg.llm.model == "gpt-4o-mini"
    assert cfg.llm.base_url == "http://lm:8000/v1"
    assert cfg.llm.api_key_env == "MYKEY"
    assert cfg.llm.temperature == 0.5
    assert cfg.extract.chunk_chars == 1000
    assert cfg.extract.max_triples_per_chunk == 10
    assert cfg.canonicalize.mode == "rules"
    assert cfg.canonicalize.aliases == {"United States": ["USA", "U.S."]}
    assert cfg.infer.enabled is False
    assert cfg.infer.max_inferred_edges == 7
    assert cfg.render.title == "demo"
    assert cfg.render.physics is False


def test_invalid_provider(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('[llm]\nprovider = "wat"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="provider"):
        load_config(p)


def test_invalid_canon_mode(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('[canonicalize]\nmode = "fuzzy"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match="mode"):
        load_config(p)


def test_aliases_must_be_strings(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text("""
[canonicalize.aliases]
"X" = [1, 2]
""", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(p)


def test_missing_file_raises(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.toml")


def test_api_key_reads_env(monkeypatch, tmp_path):
    monkeypatch.setenv("ZZ_KEY", "sk-secret")
    p = tmp_path / "c.toml"
    p.write_text('[llm]\napi_key_env = "ZZ_KEY"\n', encoding="utf-8")
    cfg = load_config(p)
    assert cfg.api_key() == "sk-secret"


def test_api_key_missing_returns_none(monkeypatch):
    monkeypatch.delenv("DOES_NOT_EXIST", raising=False)
    cfg = Config()
    cfg.llm.api_key_env = "DOES_NOT_EXIST"
    assert cfg.api_key() is None
