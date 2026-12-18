"""Gemini LLM provider using the official google-genai Python SDK."""

from __future__ import annotations

import os
import random
import re
import time
from typing import Any

from pydantic import BaseModel

from app.llm.base import LLMProvider
from app.llm.exceptions import (
    LLMConfigurationError,
    LLMMalformedOutputError,
    LLMProviderError,
    LLMTimeoutError,
)

DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_RETRY_BACKOFF_SECONDS = 1.0
MAX_RETRY_DELAY_SECONDS = 30.0

_RETRY_IN_RE = re.compile(r"retry in (\d+(?:\.\d+)?)s", re.IGNORECASE)
_RETRY_DELAY_RE = re.compile(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", re.IGNORECASE)


def _is_timeout_exception(exc: Exception) -> bool:
    """Return True if the exception represents a request timeout."""
    if isinstance(exc, TimeoutError):
        return True
    name = exc.__class__.__name__.lower()
    message = str(exc).lower()
    return "timeout" in name or "timed out" in message or "deadline exceeded" in message


def _is_rate_limit_exception(exc: Exception) -> bool:
    """Return True if the exception represents HTTP 429 / RESOURCE_EXHAUSTED."""
    text = str(exc).lower()
    return "429" in text or "resource_exhausted" in text or "rate limit" in text


def _is_non_retryable_exception(exc: Exception) -> bool:
    """Return True for permanent auth/validation/not-found errors that must not be retried."""
    text = str(exc).lower()
    return any(
        token in text
        for token in (
            "401",
            "403",
            "404",
            "not_found",
            "permission_denied",
            "unauthenticated",
            "invalid api key",
            "invalid_argument",
        )
    )


def _extract_retry_delay_seconds(exc: Exception) -> float | None:
    """Parse provider-supplied retry delay from a 429 error message, if present."""
    text = str(exc)
    for pattern in (_RETRY_IN_RE, _RETRY_DELAY_RE):
        match = pattern.search(text)
        if match:
            return min(MAX_RETRY_DELAY_SECONDS, float(match.group(1)))
    return None


class GeminiLLMProvider(LLMProvider):
    """Gemini provider backed by the official `google-genai` SDK.

    Configuration is read from environment variables by default:
    - GEMINI_API_KEY (required)
    - GEMINI_MODEL (optional, defaults to 'gemini-2.5-flash')
    - GEMINI_TIMEOUT_SECONDS (optional, defaults to 30.0)
    - GEMINI_MAX_RETRIES (optional, defaults to 2)
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        retry_backoff_seconds: float = DEFAULT_RETRY_BACKOFF_SECONDS,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY")
        self._model = model or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
        self._timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else float(os.getenv("GEMINI_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
        )
        self._max_retries = (
            max_retries
            if max_retries is not None
            else int(os.getenv("GEMINI_MAX_RETRIES", str(DEFAULT_MAX_RETRIES)))
        )
        self._retry_backoff_seconds = retry_backoff_seconds
        self._client = client
        self.total_retries = 0

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self._api_key or not self._api_key.strip():
            raise LLMConfigurationError(
                "GEMINI_API_KEY environment variable is required for GeminiLLMProvider."
            )

        from google import genai
        from google.genai import types

        timeout_ms = max(1, int(self._timeout_seconds * 1000))
        self._client = genai.Client(
            api_key=self._api_key.strip(),
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        return self._client

    def generate_structured_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
    ) -> str:
        from google.genai import types

        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=response_schema,
        )

        last_exc: Exception | None = None
        total_attempts = max(1, self._max_retries + 1)

        for attempt in range(total_attempts):
            try:
                response = client.models.generate_content(
                    model=self._model,
                    contents=user_prompt,
                    config=config,
                )
                text = getattr(response, "text", None)
                if not text or not isinstance(text, str) or not text.strip():
                    raise LLMMalformedOutputError(
                        "Gemini provider returned an empty response."
                    )
                return text
            except LLMMalformedOutputError:
                raise
            except Exception as exc:
                last_exc = exc
                is_last_attempt = attempt >= total_attempts - 1
                if not is_last_attempt and not _is_non_retryable_exception(exc):
                    self.total_retries += 1
                    provider_delay = _extract_retry_delay_seconds(exc) if _is_rate_limit_exception(exc) else None
                    if provider_delay is not None:
                        delay = min(MAX_RETRY_DELAY_SECONDS, provider_delay + random.uniform(0.1, 0.5))
                    else:
                        delay = min(
                            MAX_RETRY_DELAY_SECONDS,
                            self._retry_backoff_seconds * (2**attempt) + random.uniform(0.0, 0.25),
                        )
                    time.sleep(delay)
                    continue

                if _is_timeout_exception(exc):
                    raise LLMTimeoutError(
                        f"Gemini request timed out after {self._timeout_seconds}s: {exc}"
                    ) from exc
                raise LLMProviderError(f"Gemini provider call failed: {exc}") from exc

        raise LLMProviderError(f"Gemini provider call failed: {last_exc}")
