from typing import Any

from google import genai
from google.genai import types


class GeminiService:
    """Small wrapper around Google's official Gemini Interactions API client."""

    def __init__(self, api_key: str, client: Any | None = None) -> None:
        self.client = client or genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                # GeminiProvider owns bounded retries so it can honor Retry-After.
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )

    def create_interaction(
        self,
        *,
        model: str,
        input_text: str,
        system_instruction: str,
        response_schema: dict[str, Any],
        timeout_seconds: float,
    ) -> Any:
        return self.client.interactions.create(
            model=model,
            input=input_text,
            system_instruction=system_instruction,
            generation_config={
                "thinking_level": "low",
                "max_output_tokens": 4096,
            },
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": response_schema,
            },
            timeout=timeout_seconds,
        )
