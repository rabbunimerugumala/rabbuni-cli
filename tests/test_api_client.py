"""Tests for provider config, masked API keys, and OpenAI-compatible SSE client."""

import json
from pathlib import Path
from typing import Iterator

import httpx

from rabbuni_cli.api_client import OpenAICompatClient, _convert_messages_for_openai, _friendly_api_error
from rabbuni_cli.config import Config, mask_secret


def test_mask_secret_and_env_precedence(monkeypatch, tmp_path: Path) -> None:
    assert mask_secret("") == "(not set)"
    assert mask_secret("short") == "••••"
    assert mask_secret("AIzaSyABCDEF1234") == "AIza••••1234"

    cfg = Config(provider="google", api_key="config-secret-key-9999")
    assert cfg.is_remote_api() is True
    assert "generativelanguage.googleapis.com" in cfg.effective_api_url()
    assert cfg.api_key_source() == "config.json"

    monkeypatch.setenv("GEMINI_API_KEY", "env-gemini-key-8888")
    assert cfg.effective_api_key() == "env-gemini-key-8888"
    assert cfg.api_key_source() == "env: GEMINI_API_KEY"

    monkeypatch.setenv("RABBUNI_API_KEY", "env-generic-key-7777")
    assert cfg.effective_api_key() == "env-generic-key-7777"
    assert cfg.api_key_source() == "env: RABBUNI_API_KEY"

    # Config roundtrip persists provider & api_base_url safely
    cfg_file = tmp_path / "config.json"
    cfg.api_base_url = "https://example.com/v1"
    cfg.save(cfg_file)
    reloaded = Config.load(cfg_file)
    assert reloaded.provider == "google"
    assert reloaded.api_base_url == "https://example.com/v1"


def test_convert_messages_for_openai_preserves_tool_ids() -> None:
    messages = [
        {"role": "user", "content": "check"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "call_abc", "function": {"name": "read_file", "arguments": {"path": "a.py"}}}
            ],
        },
        {"role": "tool", "tool_call_id": "call_abc", "content": "print(1)"},
    ]
    converted = _convert_messages_for_openai(messages)
    assert converted[1]["tool_calls"][0]["id"] == "call_abc"
    assert json.loads(converted[1]["tool_calls"][0]["function"]["arguments"]) == {"path": "a.py"}
    assert converted[2]["tool_call_id"] == "call_abc"


class _FakeStreamResponse:
    def __init__(self, status_code: int, lines: list[str], body: str = ""):
        self.status_code = status_code
        self._lines = lines
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_lines(self) -> Iterator[str]:
        yield from self._lines

    def read(self) -> bytes:
        return self._body.encode("utf-8")


def test_openai_compat_streams_text_and_chunked_tool_calls(monkeypatch) -> None:
    sse_lines = [
        'data: {"choices":[{"delta":{"content":"Let me "}}]}',
        'data: {"choices":[{"delta":{"content":"check."}}]}',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"tc_1","function":{"name":"read_","arguments":"{\\"path\\":"}}]}}]}',
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"file","arguments":"\\"note.txt\\"}"}}]}}]}',
        "data: [DONE]",
    ]

    captured = {}

    class _FakeClient:
        def __init__(self, *args, **kwargs):
            captured["headers"] = kwargs.get("headers", {})

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def stream(self, method, url, json):
            captured["url"] = url
            captured["payload"] = json
            return _FakeStreamResponse(200, sse_lines)

    monkeypatch.setattr(httpx, "Client", _FakeClient)

    client = OpenAICompatClient(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        api_key="test-key-1234",
        provider_name="google",
    )
    chunks = list(
        client.chat_stream(
            model="gemini-2.5-flash",
            messages=[{"role": "user", "content": "hi"}],
            tools=[{"type": "function", "function": {"name": "read_file", "parameters": {}}}],
        )
    )
    assert captured["headers"]["Authorization"] == "Bearer test-key-1234"
    assert captured["url"].endswith("/chat/completions")
    text = "".join(c.content for c in chunks)
    assert text == "Let me check."
    final = chunks[-1]
    assert final.done is True
    assert final.tool_calls == [
        {"id": "tc_1", "type": "function", "function": {"name": "read_file", "arguments": {"path": "note.txt"}}}
    ]


def test_friendly_api_errors() -> None:
    msg_401 = _friendly_api_error(401, '{"error":{"message":"Invalid key"}}', "google")
    assert "Authentication failed" in msg_401
    assert "/key" in msg_401

    msg_429 = _friendly_api_error(429, '{"error":{"message":"Quota exceeded"}}', "google")
    assert "Rate limit" in msg_429

    msg_404 = _friendly_api_error(404, '{"error":{"message":"Model missing"}}', "openai_compat")
    assert "not found" in msg_404
