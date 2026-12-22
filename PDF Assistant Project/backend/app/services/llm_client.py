import logging
from typing import Protocol

from openai import OpenAI, OpenAIError

from app.config import get_settings

logger = logging.getLogger(__name__)


class LLMConfigurationError(Exception):
    """Raised when the configured LLM provider is invalid or missing credentials."""


class LLMProviderError(Exception):
    """Raised when the upstream LLM API call fails."""


class LLMClient(Protocol):
    """Single-method interface allowing the LLM provider to be swapped cleanly."""

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Send a system and user prompt to the model and return plain text output."""


class OpenAICompatibleLLMClient:
    """Adapter implementing LLMClient for OpenAI and OpenAI-compatible APIs (e.g., Groq)."""

    def __init__(
        self,
        api_key: str,
        model: str,
        env_var_name: str,
        provider_name: str = "openai",
        base_url: str | None = None,
        timeout_seconds: int = 30,
    ) -> None:
        if not api_key or not api_key.strip():
            raise LLMConfigurationError(
                f"{env_var_name} is not set. Add it to backend/.env before asking questions."
            )
        self._provider_name = provider_name
        self._model = model
        self._client = OpenAI(
            api_key=api_key.strip(),
            base_url=base_url,
            timeout=timeout_seconds,
        )

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
            )
        except OpenAIError as exc:
            logger.exception("%s API request failed", self._provider_name)
            raise LLMProviderError(f"LLM provider request failed: {exc}") from exc

        content = response.choices[0].message.content
        if not content:
            raise LLMProviderError("LLM provider returned an empty response.")
        return content.strip()


def get_llm_client() -> LLMClient:
    """Return the active LLMClient based on LLM_PROVIDER in configuration."""
    settings = get_settings()
    provider = settings.llm_provider.strip().lower()

    if provider == "groq":
        return OpenAICompatibleLLMClient(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            env_var_name="GROQ_API_KEY",
            provider_name="groq",
            base_url=settings.groq_base_url,
            timeout_seconds=settings.openai_timeout_seconds,
        )

    if provider == "openai":
        return OpenAICompatibleLLMClient(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
            env_var_name="OPENAI_API_KEY",
            provider_name="openai",
            timeout_seconds=settings.openai_timeout_seconds,
        )

    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{settings.llm_provider}'. Supported providers: groq, openai."
    )
