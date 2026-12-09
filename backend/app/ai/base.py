"""Provider-independent AI interface, configuration, and normalized error handling."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass
class AIProviderConfig:
    """Configuration for an external or test AI provider."""

    provider: str
    model: str
    api_key: str = ""
    timeout_seconds: int = 60
    max_tokens: int = 2500
    temperature: float = 0.1
    max_retries: int = 2


@dataclass
class AIProviderRequest:
    """Normalized prompt request sent to an AI provider."""

    system_prompt: str
    user_prompt: str
    max_tokens: int = 2500
    temperature: float = 0.1


@dataclass
class AIProviderResponse:
    """Normalized response returned by an AI provider."""

    raw_text: str
    provider: str
    model: str
    latency_ms: int
    token_usage: Dict[str, int] = field(default_factory=dict)


class AIProviderError(Exception):
    """Normalized AI provider exception."""

    def __init__(
        self,
        category: str,  # configuration_error | auth_error | rate_limit | timeout | unavailable | invalid_response
        message: str,
        *,
        provider: str = "unknown",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.message = message
        self.provider = provider
        self.retryable = retryable


class BaseAIProvider(ABC):
    """Abstract base class for LLM provider adapters."""

    def __init__(self, config: AIProviderConfig) -> None:
        self.config = config

    @abstractmethod
    async def generate_structured_json(self, request: AIProviderRequest) -> AIProviderResponse:
        """Send a prompt and return raw JSON text from the model."""
        raise NotImplementedError
