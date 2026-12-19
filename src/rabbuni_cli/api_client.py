"""OpenAI-compatible SSE streaming client (Google AI Studio, Groq, OpenRouter, LM Studio, etc.)."""

from __future__ import annotations

import json
import time
from typing import Any, Dict, Iterator, List, Optional

import httpx

from .ollama_client import ModelInfo, OllamaError, StreamChunk


class OpenAICompatClient:
    """Streams chat completions and tool calls from OpenAI-compatible APIs via httpx."""

    def __init__(
        self,
        base_url: str,
        api_key: str = "",
        timeout: float = 180.0,
        provider_name: str = "api",
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key.strip()
        self.timeout = timeout
        self.provider_name = provider_name

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def is_running(self, timeout: float = 3.0) -> bool:
        """Return True when an API base URL and key (for remote providers) are configured."""
        if not self.base_url:
            return False
        if self.provider_name == "google" and not self.api_key:
            return False
        return bool(self.api_key) or self.base_url.startswith(("http://localhost", "http://127.0.0.1"))

    def get_version(self) -> Optional[str]:
        return f"{self.provider_name}-api"

    def start_server(self, wait_seconds: float = 12.0) -> bool:  # noqa: ARG002
        return False

    def list_models(self, include_disk_fallback: bool = True) -> List[ModelInfo]:  # noqa: ARG002
        if not self.base_url:
            return []
        try:
            with httpx.Client(timeout=8.0, headers=self._headers()) as client:
                resp = client.get(f"{self.base_url}/models")
                if resp.status_code >= 400:
                    return []
                payload = resp.json()
        except (httpx.HTTPError, ValueError):
            return []

        models: List[ModelInfo] = []
        for item in payload.get("data", []):
            raw_id = str(item.get("id") or "")
            if not raw_id:
                continue
            # Google AI Studio prefixes IDs with "models/"
            clean_id = raw_id[7:] if raw_id.startswith("models/") else raw_id
            models.append(
                ModelInfo(
                    name=clean_id,
                    family=str(item.get("owned_by") or self.provider_name),
                    source="api",
                )
            )
        return models

    def chat_stream(
        self,
        *,
        model: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        options: Optional[Dict[str, Any]] = None,
    ) -> Iterator[StreamChunk]:
        if not self.base_url:
            raise OllamaError(
                f"No API base URL configured for provider '{self.provider_name}'. "
                "Run `rabbuni setup` or `rabbuni config set api_base_url <URL>`."
            )
        if not self.api_key and not self.base_url.startswith(("http://localhost", "http://127.0.0.1")):
            raise OllamaError(
                f"API key missing for provider '{self.provider_name}'. "
                "Run `/key` or `rabbuni setup`, or set `RABBUNI_API_KEY` / `GEMINI_API_KEY`."
            )

        converted_messages = _convert_messages_for_openai(messages)
        payload: Dict[str, Any] = {
            "model": model,
            "messages": converted_messages,
            "stream": True,
        }
        if options and options.get("temperature") is not None:
            payload["temperature"] = float(options["temperature"])
        if tools:
            payload["tools"] = tools

        url = f"{self.base_url}/chat/completions"
        timeout_cfg = httpx.Timeout(connect=10.0, read=self.timeout, write=30.0, pool=10.0)
        pending_calls: Dict[int, Dict[str, Any]] = {}
        start_ns = time.monotonic_ns()
        eval_tokens = 0
        prompt_tokens = 0

        try:
            with httpx.Client(timeout=timeout_cfg, headers=self._headers()) as client:
                with client.stream("POST", url, json=payload) as resp:
                    if resp.status_code >= 400:
                        body = resp.read().decode("utf-8", errors="replace")
                        raise OllamaError(_friendly_api_error(resp.status_code, body, self.provider_name))

                    for raw_line in resp.iter_lines():
                        if not raw_line:
                            continue
                        line = raw_line.strip()
                        if not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            event = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue

                        if event.get("error"):
                            raise OllamaError(_extract_api_error(event["error"]))

                        usage = event.get("usage") or {}
                        if usage.get("completion_tokens"):
                            eval_tokens = int(usage["completion_tokens"])
                        if usage.get("prompt_tokens"):
                            prompt_tokens = int(usage["prompt_tokens"])

                        choices = event.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}

                        content_piece = delta.get("content") or ""
                        thinking_piece = delta.get("reasoning_content") or ""

                        for tc_delta in delta.get("tool_calls") or []:
                            idx = int(tc_delta.get("index", 0))
                            entry = pending_calls.setdefault(
                                idx,
                                {
                                    "id": "",
                                    "type": "function",
                                    "function": {"name": "", "arguments": ""},
                                },
                            )
                            if tc_delta.get("id"):
                                entry["id"] = str(tc_delta["id"])
                            fn_delta = tc_delta.get("function") or {}
                            if fn_delta.get("name"):
                                entry["function"]["name"] += str(fn_delta["name"])
                            if fn_delta.get("arguments"):
                                entry["function"]["arguments"] += str(fn_delta["arguments"])

                        if content_piece or thinking_piece:
                            if content_piece:
                                eval_tokens += max(1, len(content_piece) // 4)
                            yield StreamChunk(
                                content=content_piece,
                                thinking=thinking_piece,
                                done=False,
                            )

        except httpx.ConnectError as exc:
            raise OllamaError(f"Cannot reach API endpoint at {self.base_url}: {exc}") from exc
        except httpx.TimeoutException as exc:
            raise OllamaError(f"API request timed out after {self.timeout:.0f}s.") from exc
        except httpx.HTTPError as exc:
            raise OllamaError(f"API HTTP error: {exc}") from exc

        finalized_calls: List[Dict[str, Any]] = []
        for idx in sorted(pending_calls):
            item = pending_calls[idx]
            raw_args = item["function"]["arguments"].strip() or "{}"
            try:
                parsed_args = json.loads(raw_args)
            except json.JSONDecodeError:
                parsed_args = {}
            finalized_calls.append(
                {
                    "id": item["id"] or f"call_{idx}",
                    "type": "function",
                    "function": {
                        "name": item["function"]["name"],
                        "arguments": parsed_args,
                    },
                }
            )

        elapsed_ns = max(1, time.monotonic_ns() - start_ns)
        yield StreamChunk(
            tool_calls=finalized_calls,
            done=True,
            prompt_eval_count=prompt_tokens,
            eval_count=eval_tokens,
            eval_duration_ns=elapsed_ns,
            total_duration_ns=elapsed_ns,
        )


def _convert_messages_for_openai(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Normalize internal message dicts to OpenAI-compatible chat/completions format."""
    output: List[Dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role", "user")
        entry: Dict[str, Any] = {"role": role, "content": msg.get("content") or ""}
        if role == "assistant" and msg.get("tool_calls"):
            converted_calls: List[Dict[str, Any]] = []
            for idx, call in enumerate(msg["tool_calls"]):
                fn = call.get("function") or {}
                args = fn.get("arguments") or {}
                args_str = args if isinstance(args, str) else json.dumps(args)
                converted_calls.append(
                    {
                        "id": str(call.get("id") or f"call_{idx}"),
                        "type": "function",
                        "function": {"name": str(fn.get("name") or ""), "arguments": args_str},
                    }
                )
            entry["tool_calls"] = converted_calls
        elif role == "tool":
            entry["tool_call_id"] = str(msg.get("tool_call_id") or "call_0")
        output.append(entry)
    return output


def _extract_api_error(err: Any) -> str:
    if isinstance(err, dict):
        return str(err.get("message") or err.get("status") or json.dumps(err))
    if isinstance(err, list) and err:
        return _extract_api_error(err[0])
    return str(err)


def _friendly_api_error(status: int, body: str, provider_name: str) -> str:
    detail = ""
    try:
        parsed = json.loads(body)
        if isinstance(parsed, dict) and parsed.get("error"):
            detail = _extract_api_error(parsed["error"])
        elif isinstance(parsed, list) and parsed:
            detail = _extract_api_error(parsed[0])
    except json.JSONDecodeError:
        detail = body.strip()[:300]

    if status in (401, 403):
        hint = "Check your API key with `/key` or `rabbuni setup`."
        return f"Authentication failed ({status}) for {provider_name}. {hint} {detail}".strip()
    if status == 429:
        return f"Rate limit reached (429) for {provider_name}. Wait a moment or switch models. {detail}".strip()
    if status == 404:
        return f"Endpoint or model not found (404) for {provider_name}. Check `/model` and `api_base_url`. {detail}".strip()
    return f"API error ({status}) from {provider_name}: {detail or 'Unknown error'}"
