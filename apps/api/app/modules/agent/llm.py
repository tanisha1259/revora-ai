"""OpenAI-compatible LLM adapter suitable for Groq and similar providers.

The adapter is intentionally small and provider-independent: it sends chat
completions with OpenAI-style tools, validates the response shape, and raises
typed errors. It never logs the API key, prompt text, or raw provider body.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


class LlmError(Exception):
    """Base class for provider failures that must degrade gracefully."""


class LlmNotConfiguredError(LlmError):
    """No API key or model is configured."""


class LlmRateLimitError(LlmError):
    """The provider rejected the request because of rate limits."""


class LlmProviderError(LlmError):
    """The provider is unreachable, timed out, or returned an invalid response."""


@dataclass(frozen=True)
class LlmToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class LlmToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class LlmCompletion:
    content: str | None
    tool_calls: list[LlmToolCall] = field(default_factory=list)
    model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str | None = None
    latency_ms: int = 0


def provider_name(base_url: str) -> str:
    host = base_url.lower()
    if "groq" in host:
        return "groq"
    if "openai" in host:
        return "openai"
    return "openai-compatible"


class OpenAICompatibleClient:
    """Minimal chat-completions client with tool calling."""

    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None) -> None:
        self._settings = settings
        self._transport = transport

    @property
    def configured(self) -> bool:
        return self._settings.agent_llm_configured

    @property
    def model(self) -> str | None:
        return self._settings.agent_llm_model

    def _headers(self) -> dict[str, str]:
        api_key = self._settings.get_agent_llm_api_key()
        if not api_key:
            raise LlmNotConfiguredError("No LLM API key is configured.")
        return {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[LlmToolSpec],
    ) -> LlmCompletion:
        if not self.configured:
            raise LlmNotConfiguredError("The LLM provider is not configured.")

        payload: dict[str, Any] = {
            "model": self._settings.agent_llm_model,
            "messages": messages,
            "temperature": self._settings.agent_llm_temperature,
            "max_tokens": self._settings.agent_llm_max_tokens,
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.parameters,
                    },
                }
                for tool in tools
            ]
            payload["tool_choice"] = "auto"

        url = f"{self._settings.agent_llm_base_url.rstrip('/')}/chat/completions"
        started_at = time.perf_counter()
        try:
            with httpx.Client(
                timeout=self._settings.agent_llm_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = client.post(url, headers=self._headers(), json=payload)
        except httpx.TimeoutException as exc:
            raise LlmProviderError("The language model provider timed out.") from exc
        except httpx.HTTPError as exc:
            raise LlmProviderError("The language model provider is unreachable.") from exc

        latency_ms = int((time.perf_counter() - started_at) * 1000)
        if response.status_code == 429:
            raise LlmRateLimitError("The language model provider rate limit was reached.")
        if response.status_code >= 400:
            # Never include the response body: it can echo prompts or request IDs.
            raise LlmProviderError(
                f"The language model provider returned status {response.status_code}."
            )

        try:
            body = response.json()
            choice = body["choices"][0]
            message = choice["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LlmProviderError(
                "The language model provider returned an invalid response."
            ) from exc

        usage = body.get("usage") or {}
        calls: list[LlmToolCall] = []
        for raw in message.get("tool_calls") or []:
            function = (raw or {}).get("function") or {}
            name = function.get("name")
            arguments = function.get("arguments")
            if not isinstance(name, str) or not name:
                raise LlmProviderError("The provider returned a tool call without a name.")
            try:
                parsed = json.loads(arguments or "{}")
            except (TypeError, ValueError) as exc:
                raise LlmProviderError(
                    "The provider returned tool arguments that are not valid JSON."
                ) from exc
            if not isinstance(parsed, dict):
                raise LlmProviderError("Tool arguments must be a JSON object.")
            calls.append(
                LlmToolCall(
                    id=str(raw.get("id") or f"call_{len(calls) + 1}"),
                    name=name,
                    arguments=parsed,
                )
            )

        return LlmCompletion(
            content=message.get("content"),
            tool_calls=calls,
            model=body.get("model") or self._settings.agent_llm_model,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            finish_reason=choice.get("finish_reason"),
            latency_ms=latency_ms,
        )


def provider_status(settings: Settings) -> dict[str, object]:
    configured = settings.agent_llm_configured
    return {
        "configured": configured,
        "mode": "llm" if configured else "guided",
        "provider": provider_name(settings.agent_llm_base_url),
        "model": settings.agent_llm_model if configured else None,
        "base_url": settings.agent_llm_base_url.rstrip("/"),
        "message": (
            "An OpenAI-compatible provider is configured. Tool calls are validated and every "
            "number comes from deterministic tools."
            if configured
            else "No LLM provider is configured. Guided analysis is deterministic and is not "
            "LLM-powered."
        ),
        "limits": {
            "max_iterations": settings.agent_max_iterations,
            "max_tool_calls": settings.agent_max_tool_calls,
            "max_input_chars": settings.agent_max_input_chars,
            "max_runtime_seconds": settings.agent_max_runtime_seconds,
            "max_tokens": settings.agent_llm_max_tokens,
        },
    }
