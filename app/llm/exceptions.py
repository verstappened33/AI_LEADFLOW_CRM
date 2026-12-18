"""Domain exceptions for LLM provider interactions."""

from __future__ import annotations


class LLMProviderError(Exception):
    """Base exception raised when an LLM provider call fails."""


class LLMConfigurationError(LLMProviderError):
    """Raised when required LLM provider configuration (e.g., API key) is missing."""


class LLMTimeoutError(LLMProviderError):
    """Raised when an LLM provider request exceeds the configured timeout."""


class LLMMalformedOutputError(LLMProviderError):
    """Raised when an LLM provider returns empty, non-JSON, or schema-invalid output."""
