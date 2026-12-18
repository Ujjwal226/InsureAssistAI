from typing import Any, Optional

from groq import APIConnectionError, APIError, APITimeoutError, Groq, RateLimitError

from app.core.config import settings


class LLMProviderError(Exception):
    """Raised when the Groq LLM provider encounters a rate limit, timeout, or API error."""

    def __init__(self, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.status_code = status_code


class GroqProvider:
    """Reusable Groq LLM service layer with configurable timeout and error handling."""

    def __init__(
        self,
        model: Optional[str] = None,
        timeout: float = 30.0,
        client: Optional[Groq] = None,
    ) -> None:
        self.model = model or settings.GROQ_MODEL
        self.timeout = timeout
        self._client = client

    @property
    def client(self) -> Groq:
        if self._client is None:
            self._client = Groq(
                api_key=settings.GROQ_API_KEY,
                timeout=self.timeout,
            )
        return self._client

    def chat_completion(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.1,
    ) -> str:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature,
            )
            return (response.choices[0].message.content or "").strip()
        except RateLimitError as exc:
            raise LLMProviderError(
                "LLM rate limit exceeded. Please retry shortly.",
                status_code=429,
            ) from exc
        except APITimeoutError as exc:
            raise LLMProviderError(
                "LLM request timed out.",
                status_code=504,
            ) from exc
        except (APIConnectionError, APIError) as exc:
            raise LLMProviderError(
                "LLM service temporarily unavailable.",
                status_code=503,
            ) from exc
