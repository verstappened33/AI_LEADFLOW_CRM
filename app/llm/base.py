"""Model-independent LLM provider interface.

Allows swapping between Gemini, OpenAI, or other providers without
modifying the qualification service or API layer.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel


class LLMProvider(ABC):
    """Abstract interface for structured JSON generation from an LLM."""

    @abstractmethod
    def generate_structured_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[BaseModel],
    ) -> str:
        """Invoke the underlying LLM and return a raw JSON string matching response_schema.

        Raises:
            LLMConfigurationError: If provider credentials/config are missing.
            LLMTimeoutError: If the provider request times out.
            LLMProviderError: For other upstream provider failures.
        """
