"""LLM client tests via httpx.MockTransport."""
from __future__ import annotations

import json

import httpx
import pytest

from kgbuilder.llm import (LLMError, OllamaClient, OpenAIClient,
                           parse_json_relaxed)


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_parse_json_relaxed_handles_fenced_json():
    raw = "```json\n{\"a\": 1}\n```"
    assert parse_json_relaxed(raw) == {"a": 1}


def test_parse_json_relaxed_handles_prefix_text():
    raw = "Here is the JSON:\n{\"a\": 1, \"b\": [2, 3]}\nthanks"
    assert parse_json_relaxed(raw) == {"a": 1, "b": [2, 3]}


def test_parse_json_relaxed_finds_object_in_strings_with_braces():
    raw = '{"q": "an } inside a string", "r": 7}'
    assert parse_json_relaxed(raw) == {"q": "an } inside a string", "r": 7}


def test_parse_json_relaxed_raises_on_garbage():
    with pytest.raises(LLMError):
        parse_json_relaxed("absolutely not json")


def test_openai_request_shape_and_auth():
    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        seen["auth"] = req.headers.get("authorization")
        body = json.loads(req.read())
        seen["body"] = body
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"triples": []}'}}]
        })

    c = OpenAIClient(model="gpt-4o-mini", api_key="sk-x",
                     client=_client(handler))
    out = c.chat_json("system", "user")
    assert out == {"triples": []}
    assert "/v1/chat/completions" in seen["url"]
    assert seen["auth"] == "Bearer sk-x"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["model"] == "gpt-4o-mini"


def test_openai_compatible_base_url():
    def handler(req):
        assert "lmstudio.local" in str(req.url)
        return httpx.Response(200, json={
            "choices": [{"message": {"content": '{"ok": true}'}}]
        })
    c = OpenAIClient(model="m", api_key=None,
                     base_url="http://lmstudio.local/v1",
                     client=_client(handler))
    assert c.chat_json("s", "u") == {"ok": True}


def test_openai_raises_on_http_error():
    def handler(req):
        return httpx.Response(500, text="kaboom")
    c = OpenAIClient(model="m", api_key="k", client=_client(handler))
    with pytest.raises(LLMError, match="500"):
        c.chat_json("s", "u")


def test_ollama_request_shape():
    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        body = json.loads(req.read())
        seen["body"] = body
        return httpx.Response(200, json={
            "message": {"content": '{"triples": [{"subject":"a","predicate":"p","object":"b"}]}'}
        })

    c = OllamaClient(model="llama3.1:8b", client=_client(handler))
    out = c.chat_json("s", "u")
    assert out["triples"][0]["subject"] == "a"
    assert "/api/chat" in seen["url"]
    assert seen["body"]["format"] == "json"
    assert seen["body"]["stream"] is False


def test_ollama_missing_message_raises():
    def handler(req):
        return httpx.Response(200, json={"oops": True})
    c = OllamaClient(model="m", client=_client(handler))
    with pytest.raises(LLMError):
        c.chat_json("s", "u")
