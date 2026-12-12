"""LLM clients — JSON-only chat for kgbuilder.

Two implementations:
  - OpenAIClient — works with api.openai.com and any OpenAI-compatible
    base URL (LM Studio, vLLM, OpenRouter, etc.).
  - OllamaClient — talks to a local Ollama server's /api/chat.

Both expose the same `chat_json(system, user) → dict` method.
A `StubClient` is provided for tests.
"""
from __future__ import annotations

import json
import re
from typing import Callable, List, Optional, Protocol

import httpx


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
    name: str

    def chat_json(self, system: str, user: str) -> dict: ...


# ------------------------------------------------------------------ helpers


_FENCE_RE = re.compile(r"^```(?:json)?\s*\n(.*?)\n```\s*$", re.DOTALL)


def parse_json_relaxed(text: str) -> dict:
    """Parse a JSON object, tolerating fenced code blocks + leading prose."""
    s = text.strip()
    m = _FENCE_RE.match(s)
    if m:
        s = m.group(1).strip()
    # Some models prefix with "Here is the JSON:". Find the first { and
    # the matching closing brace by simple bracket count.
    if not s.startswith("{"):
        i = s.find("{")
        if i < 0:
            raise LLMError(f"no JSON object found in response: {text[:200]!r}")
        s = s[i:]
    depth = 0
    end = -1
    in_str = False
    esc = False
    for idx, ch in enumerate(s):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = idx + 1
                    break
    if end < 0:
        raise LLMError(f"unterminated JSON in response: {text[:200]!r}")
    try:
        return json.loads(s[:end])
    except json.JSONDecodeError as exc:
        raise LLMError(f"invalid JSON in response: {exc}: {s[:200]!r}") from exc


# ------------------------------------------------------------------ OpenAI


class OpenAIClient:
    name = "openai"

    def __init__(self, *, model: str, api_key: Optional[str] = None,
                 base_url: Optional[str] = None,
                 temperature: float = 0.0,
                 client: Optional[httpx.Client] = None,
                 timeout: float = 120.0):
        self.model = model
        self.api_key = api_key
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.temperature = temperature
        self._client = client or httpx.Client(timeout=timeout)

    def chat_json(self, system: str, user: str) -> dict:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = {
            "model": self.model,
            "temperature": self.temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            r = self._client.post(f"{self.base_url}/chat/completions",
                                   headers=headers, json=body)
        except httpx.HTTPError as exc:
            raise LLMError(f"openai request failed: {exc}") from exc
        if r.status_code >= 400:
            raise LLMError(f"openai HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"openai missing content: {data!r}") from exc
        return parse_json_relaxed(content)


# ------------------------------------------------------------------ Ollama


class OllamaClient:
    name = "ollama"

    def __init__(self, *, model: str, base_url: Optional[str] = None,
                 temperature: float = 0.0,
                 client: Optional[httpx.Client] = None,
                 timeout: float = 600.0):
        self.model = model
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.temperature = temperature
        self._client = client or httpx.Client(timeout=timeout)

    def chat_json(self, system: str, user: str) -> dict:
        body = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"temperature": self.temperature},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            r = self._client.post(f"{self.base_url}/api/chat", json=body)
        except httpx.HTTPError as exc:
            raise LLMError(f"ollama request failed: {exc}") from exc
        if r.status_code >= 400:
            raise LLMError(f"ollama HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMError(f"ollama missing message.content: {data!r}") from exc
        return parse_json_relaxed(content)


# ------------------------------------------------------------------ Stub


class StubClient:
    """Test-only client that returns canned responses or runs a callback.

    `responses`: list of dicts to return in order
    `script`: callable taking (system, user) → dict (overrides responses)
    """
    name = "stub"

    def __init__(self, *, responses: Optional[List[dict]] = None,
                 script: Optional[Callable[[str, str], dict]] = None):
        self._responses = list(responses or [])
        self._script = script
        self.calls: list[tuple[str, str]] = []

    def chat_json(self, system: str, user: str) -> dict:
        self.calls.append((system, user))
        if self._script is not None:
            return self._script(system, user)
        if not self._responses:
            return {}
        return self._responses.pop(0)


# ------------------------------------------------------------------ factory


def make_client(cfg, *, http_client: Optional[httpx.Client] = None) -> LLMClient:
    """Build a client from a kgbuilder.config.Config.llm section."""
    p = cfg.llm.provider
    # "xai" (Grok) reuses the OpenAI client: the xAI API is
    # chat-completions compatible.
    if p in ("openai", "xai"):
        return OpenAIClient(model=cfg.llm.model,
                             api_key=cfg.api_key(),
                             base_url=cfg.llm.base_url,
                             temperature=cfg.llm.temperature,
                             timeout=cfg.llm.timeout,
                             client=http_client)
    if p == "ollama":
        return OllamaClient(model=cfg.llm.model,
                             base_url=cfg.llm.base_url,
                             temperature=cfg.llm.temperature,
                             timeout=cfg.llm.timeout,
                             client=http_client)
    raise LLMError(f"unknown llm.provider: {p}")
