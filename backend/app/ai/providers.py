"""AI Provider Implementations (OpenAI, Anthropic, Gemini) and Test Adapter.

Handles HTTP communication, bounded retries with exponential backoff,
timeouts, rate limits, and normalized error mapping.
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Callable, Dict, Optional
import httpx

from app.ai.base import (
    AIProviderConfig,
    AIProviderError,
    AIProviderRequest,
    AIProviderResponse,
    BaseAIProvider,
)
from app.core.config import Settings


class _HTTPProviderMixin:
    """Shared bounded retry and error normalization logic for HTTP-based LLM providers."""

    config: AIProviderConfig

    async def _post_with_retries(
        self,
        url: str,
        *,
        headers: Dict[str, str],
        payload: Dict[str, Any],
    ) -> httpx.Response:
        last_error: Optional[AIProviderError] = None
        for attempt in range(self.config.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=float(self.config.timeout_seconds)) as client:
                    resp = await client.post(url, headers=headers, json=payload)

                if resp.status_code == 200:
                    return resp
                if resp.status_code in (401, 403):
                    raise AIProviderError(
                        "auth_error",
                        f"AI provider authentication failed (HTTP {resp.status_code}).",
                        provider=self.config.provider,
                        retryable=False,
                    )
                if resp.status_code == 429:
                    last_error = AIProviderError(
                        "rate_limit",
                        "AI provider rate limit exceeded.",
                        provider=self.config.provider,
                        retryable=True,
                    )
                elif resp.status_code >= 500:
                    last_error = AIProviderError(
                        "unavailable",
                        f"AI provider returned HTTP {resp.status_code}.",
                        provider=self.config.provider,
                        retryable=True,
                    )
                else:
                    raise AIProviderError(
                        "invalid_response",
                        f"AI provider rejected request with HTTP {resp.status_code}.",
                        provider=self.config.provider,
                        retryable=False,
                    )
            except httpx.TimeoutException:
                last_error = AIProviderError(
                    "timeout",
                    f"AI provider timed out after {self.config.timeout_seconds}s.",
                    provider=self.config.provider,
                    retryable=True,
                )
            except httpx.RequestError as exc:
                last_error = AIProviderError(
                    "unavailable",
                    f"AI provider connection failed: {type(exc).__name__}",
                    provider=self.config.provider,
                    retryable=True,
                )

            if attempt < self.config.max_retries and last_error and last_error.retryable:
                await asyncio.sleep(min(2 ** attempt, 8))
            else:
                break

        raise last_error or AIProviderError("unavailable", "AI provider request failed.", provider=self.config.provider)


class OpenAIProvider(BaseAIProvider, _HTTPProviderMixin):
    """OpenAI Chat Completions JSON-mode adapter."""

    async def generate_structured_json(self, request: AIProviderRequest) -> AIProviderResponse:
        if not self.config.api_key:
            raise AIProviderError("configuration_error", "OpenAI API key is not configured.", provider="openai")

        start = time.monotonic()
        resp = await self._post_with_retries(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            payload={
                "model": self.config.model,
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": request.system_prompt},
                    {"role": "user", "content": request.user_prompt},
                ],
            },
        )
        data = resp.json()
        raw_text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return AIProviderResponse(
            raw_text=raw_text,
            provider="openai",
            model=self.config.model,
            latency_ms=int((time.monotonic() - start) * 1000),
            token_usage={
                "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                "completion_tokens": int(usage.get("completion_tokens", 0)),
                "total_tokens": int(usage.get("total_tokens", 0)),
            },
        )


class AnthropicProvider(BaseAIProvider, _HTTPProviderMixin):
    """Anthropic Messages API adapter."""

    async def generate_structured_json(self, request: AIProviderRequest) -> AIProviderResponse:
        if not self.config.api_key:
            raise AIProviderError("configuration_error", "Anthropic API key is not configured.", provider="anthropic")

        start = time.monotonic()
        resp = await self._post_with_retries(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.config.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            payload={
                "model": self.config.model,
                "max_tokens": request.max_tokens,
                "temperature": request.temperature,
                "system": request.system_prompt,
                "messages": [{"role": "user", "content": request.user_prompt}],
            },
        )
        data = resp.json()
        raw_text = data["content"][0]["text"]
        usage = data.get("usage", {})
        return AIProviderResponse(
            raw_text=raw_text,
            provider="anthropic",
            model=self.config.model,
            latency_ms=int((time.monotonic() - start) * 1000),
            token_usage={
                "prompt_tokens": int(usage.get("input_tokens", 0)),
                "completion_tokens": int(usage.get("output_tokens", 0)),
                "total_tokens": int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0)),
            },
        )


class GeminiProvider(BaseAIProvider, _HTTPProviderMixin):
    """Google Gemini generateContent REST adapter."""

    async def generate_structured_json(self, request: AIProviderRequest) -> AIProviderResponse:
        if not self.config.api_key:
            raise AIProviderError("configuration_error", "Gemini API key is not configured.", provider="gemini")

        start = time.monotonic()
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.config.model}:generateContent?key={self.config.api_key}"
        )
        resp = await self._post_with_retries(
            url,
            headers={"Content-Type": "application/json"},
            payload={
                "system_instruction": {"parts": [{"text": request.system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": request.user_prompt}]}],
                "generationConfig": {
                    "temperature": request.temperature,
                    "maxOutputTokens": request.max_tokens,
                    "responseMimeType": "application/json",
                },
            },
        )
        data = resp.json()
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        usage = data.get("usageMetadata", {})
        return AIProviderResponse(
            raw_text=raw_text,
            provider="gemini",
            model=self.config.model,
            latency_ms=int((time.monotonic() - start) * 1000),
            token_usage={
                "prompt_tokens": int(usage.get("promptTokenCount", 0)),
                "completion_tokens": int(usage.get("candidatesTokenCount", 0)),
                "total_tokens": int(usage.get("totalTokenCount", 0)),
            },
        )


class DeterministicTestProvider(BaseAIProvider):
    """Deterministic test-only AI adapter for isolated unit/integration tests."""

    def __init__(
        self,
        response_fn: Optional[Callable[[AIProviderRequest], str]] = None,
        model: str = "deterministic-test-model",
    ) -> None:
        super().__init__(AIProviderConfig(provider="test", model=model))
        self.response_fn = response_fn
        self.recorded_requests: list[AIProviderRequest] = []

    async def generate_structured_json(self, request: AIProviderRequest) -> AIProviderResponse:
        self.recorded_requests.append(request)
        if self.response_fn:
            raw_text = self.response_fn(request)
        else:
            raw_text = json.dumps({
                "status": "insufficient_evidence",
                "executive_summary": "No telemetry evidence was provided to determine a root cause.",
                "severity_assessment": "info",
                "hypotheses": [],
                "supporting_evidence_ids": ["INC-001"],
                "contradicting_evidence_ids": [],
                "impact_assessment": {
                    "affected_services": [],
                    "observed_symptoms": [],
                    "impact_indicators": [],
                    "time_window": "unknown",
                    "known_unknowns": ["No logs or traces available"],
                },
                "recommended_actions": [],
                "evidence_summary": "Only incident metadata was available.",
                "limitations": ["Telemetry logs and traces were absent."],
            })

        return AIProviderResponse(
            raw_text=raw_text,
            provider="test",
            model=self.config.model,
            latency_ms=5,
            token_usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        )


def create_ai_provider(settings: Settings) -> BaseAIProvider:
    """Instantiate configured AI provider or raise explicit configuration_error."""
    if not settings.ai_enabled:
        raise AIProviderError(
            "configuration_error",
            "AI investigation is disabled (TRACELENS_AI_ENABLED=false).",
            provider=settings.ai_provider,
        )

    provider_name = settings.ai_provider.lower().strip()
    cfg = AIProviderConfig(
        provider=provider_name,
        model=settings.ai_model,
        api_key=settings.ai_api_key,
        timeout_seconds=settings.ai_timeout_seconds,
    )

    if provider_name == "openai":
        if not cfg.api_key:
            raise AIProviderError("configuration_error", "TRACELENS_AI_API_KEY is required for OpenAI.", provider="openai")
        return OpenAIProvider(cfg)
    if provider_name == "anthropic":
        if not cfg.api_key:
            raise AIProviderError("configuration_error", "TRACELENS_AI_API_KEY is required for Anthropic.", provider="anthropic")
        return AnthropicProvider(cfg)
    if provider_name == "gemini":
        if not cfg.api_key:
            raise AIProviderError("configuration_error", "TRACELENS_AI_API_KEY is required for Gemini.", provider="gemini")
        return GeminiProvider(cfg)

    raise AIProviderError(
        "configuration_error",
        f"Unsupported or unconfigured AI provider '{settings.ai_provider}'. Configure openai, anthropic, or gemini.",
        provider=settings.ai_provider,
    )
