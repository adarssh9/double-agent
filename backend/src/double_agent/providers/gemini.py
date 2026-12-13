"""Google Gemini through the google-genai SDK, with native JSON-schema structured output.

Model ids are written ``gemini/<model>`` in a lineup so they can sit next to Groq models.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from google.genai import errors, types
from langsmith import traceable

from ..engine import ActionMeta
from ..players.base import InvalidMove
from ..players.llm import Completion, QuotaExhaustedError

PREFIX = "gemini/"
MAX_WAIT_S = 120.0
_RETRY = re.compile(r"retry(?:Delay)?['\"]?\s*(?:in|:)\s*['\"]?([\d.]+)s", re.IGNORECASE)


def parse_retry(text: str) -> float | None:
    """Seconds from Gemini's "Please retry in 23.4s" or a RetryInfo retryDelay of '23s'."""
    match = _RETRY.search(text)
    return float(match.group(1)) if match else None


def is_daily_cap(text: str) -> bool:
    lowered = text.lower()
    return "perday" in lowered or "per day" in lowered or "limit: 0" in lowered


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _outputs(response: Any) -> dict[str, Any]:
    usage = getattr(response, "usage_metadata", None)
    out: dict[str, Any] = {"text": getattr(response, "text", None)}
    if usage is not None:
        completion = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        out["usage_metadata"] = {
            "input_tokens": usage.prompt_token_count or 0,
            "output_tokens": completion,
            "total_tokens": (usage.prompt_token_count or 0) + completion,
        }
    return out


class GeminiBackend:
    def __init__(
        self,
        model: str,
        client: Any,
        *,
        temperature: float = 0.8,
        max_output_tokens: int = 4096,
        timeout_s: float = 120.0,
    ) -> None:
        self.model = model if model.startswith(PREFIX) else PREFIX + model
        self.api_model = self.model.removeprefix(PREFIX)
        self.client = client
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.timeout_s = timeout_s

    async def complete(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> Completion:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        user = "\n\n".join(m["content"] for m in messages if m["role"] != "system")
        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema["schema"],
            temperature=self.temperature,
            max_output_tokens=self.max_output_tokens,
        )
        delay = 2.0
        for _ in range(8):
            started = time.perf_counter()
            try:
                # A hung connection must not freeze the game: give up on the call and retry.
                response = await asyncio.wait_for(
                    self._generate(
                        contents=user,
                        generation_config=config,
                        langsmith_extra={
                            "metadata": {"ls_provider": "google", "ls_model_name": self.api_model}
                        },
                    ),
                    timeout=self.timeout_s,
                )
            except TimeoutError:
                delay = min(delay * 2, 60)
                continue
            except errors.ClientError as exc:
                text = str(exc)
                if exc.code == 429:
                    wait = parse_retry(text) or delay
                    if is_daily_cap(text) or wait > MAX_WAIT_S:
                        raise QuotaExhaustedError(
                            f"Gemini quota for {self.api_model} is used up: {exc.message}"
                        ) from exc
                    await asyncio.sleep(wait)
                    delay = min(delay * 2, 60)
                    continue
                if exc.code == 400:
                    meta = ActionMeta(model=self.model, latency_ms=_ms(started))
                    raise InvalidMove([f"Your reply was rejected: {exc.message}"], meta) from exc
                raise
            except errors.ServerError:  # overloaded or a transient failure
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
                continue
            usage = response.usage_metadata
            completion = None
            if usage is not None:
                completion = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
            return Completion(
                content=response.text or "",
                prompt_tokens=usage.prompt_token_count if usage else None,
                completion_tokens=completion,
                latency_ms=_ms(started),
            )
        raise QuotaExhaustedError(f"{self.api_model} kept failing; try again later")

    @traceable(
        run_type="llm",
        name="gemini.generate_content",
        process_inputs=lambda inputs: {"contents": inputs["contents"]},
        process_outputs=_outputs,
    )
    async def _generate(
        self, *, contents: str, generation_config: types.GenerateContentConfig
    ) -> Any:
        # (Not named `config`: LangSmith's tracer reserves that argument name.)
        return await self.client.aio.models.generate_content(
            model=self.api_model, contents=contents, config=generation_config
        )
