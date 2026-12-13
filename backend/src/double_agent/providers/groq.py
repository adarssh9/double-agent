"""Groq chat completions, pooled across several API keys.

Each key belongs to its own Groq organisation with its own per-model quota (tokens per minute
and per day). Requests rotate across keys; when a key hits a limit for a model it is benched
for that model until the limit resets, and the request moves to the next key immediately.
Only when every key is benched for a long time does the game stop (and it can be resumed).
"""

from __future__ import annotations

import asyncio
import itertools
import json
import re
import time
from collections.abc import Sequence
from typing import Any

import groq
from langsmith import traceable

from ..engine import ActionMeta
from ..players.base import InvalidMove
from ..players.llm import THINK_BLOCK, Completion, QuotaExhaustedError, dump_model, extract_json

JSON_MODE = {"type": "json_object"}
MAX_WAIT_S = 120.0
_TRY_AGAIN = re.compile(r"try again in (?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?", re.IGNORECASE)


def parse_wait(text: str) -> float | None:
    """Seconds from Groq's 'Please try again in 23m26.59s' (also '2h3m', '1.5s')."""
    match = _TRY_AGAIN.search(text)
    if not match or not any(match.groups()):
        return None
    hours, minutes, seconds = match.groups()
    return int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds or 0)


def retry_after(exc: groq.APIStatusError) -> float | None:
    try:
        return float(exc.response.headers.get("retry-after", ""))
    except ValueError:
        return None


def model_options(model: str, effort: str | None) -> dict[str, Any]:
    """Per-family request options. Unknown families get none, to stay safe."""
    if model.startswith("openai/gpt-oss"):
        options: dict[str, Any] = {"include_reasoning": False}
        if effort:
            options["reasoning_effort"] = effort
        return options
    if model.startswith("qwen/"):
        # Qwen thinks out loud in <think> tags inside the reply by default, which breaks JSON.
        return {"reasoning_format": "hidden"}
    return {}


def supports_strict_schema(model: str) -> bool:
    return model.startswith("openai/gpt-oss")


def schema_unsupported(exc: groq.BadRequestError) -> bool:
    text = str(exc).lower()
    return "json_validate_failed" not in text and (
        "json_schema" in text or "response_format" in text
    )


def _error_body(exc: groq.APIStatusError) -> dict[str, Any]:
    body = exc.body if isinstance(exc.body, dict) else {}
    inner = body.get("error")
    return inner if isinstance(inner, dict) else body


def salvage_generation(exc: groq.BadRequestError) -> dict[str, Any] | None:
    """Recover the move from a rejected generation, e.g. JSON wrapped in a stray tool call."""
    failed = _error_body(exc).get("failed_generation")
    if not isinstance(failed, str) or not failed.strip():
        return None
    failed = THINK_BLOCK.sub("", failed)
    try:
        data = extract_json(failed)
    except ValueError:
        return None
    arguments = data.get("arguments")
    if isinstance(arguments, str):
        try:
            arguments = extract_json(arguments)
        except ValueError:
            return None
    return arguments if isinstance(arguments, dict) else data


def rejection_reason(exc: groq.BadRequestError) -> str:
    code = _error_body(exc).get("code")
    if code == "json_validate_failed":
        return "Your reply was not valid JSON."
    return f"Your reply was rejected ({code or 'bad request'}). Reply with the JSON object only."


def _llm_outputs(response: Any) -> Any:
    """The completion for LangSmith, with token usage in the shape LangSmith counts."""
    data = dump_model(response)
    usage = getattr(response, "usage", None)
    if isinstance(data, dict) and usage is not None:
        data["usage_metadata"] = {
            "input_tokens": usage.prompt_tokens,
            "output_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        }
    return data


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


class GroqKeyPool:
    """Several Groq clients (one per API key) that requests rotate across."""

    def __init__(self, clients: Sequence[Any]) -> None:
        if not clients:
            raise ValueError("a key pool needs at least one client")
        self.clients = list(clients)
        self._benched: dict[tuple[int, str], float] = {}
        self._turn = itertools.count()

    @classmethod
    def from_keys(cls, keys: Sequence[str]) -> GroqKeyPool:
        return cls([groq.AsyncGroq(api_key=key, max_retries=1, timeout=90) for key in keys])

    def __len__(self) -> int:
        return len(self.clients)

    def acquire(self, model: str) -> tuple[int, Any] | None:
        """The next key that is not benched for this model, or None."""
        now = time.monotonic()
        start = next(self._turn)
        for offset in range(len(self.clients)):
            index = (start + offset) % len(self.clients)
            if self._benched.get((index, model), 0.0) <= now:
                return index, self.clients[index]
        return None

    def bench(self, index: int, model: str, seconds: float) -> None:
        until = time.monotonic() + seconds
        self._benched[(index, model)] = max(self._benched.get((index, model), 0.0), until)

    def wait_time(self, model: str) -> float:
        """Seconds until some key is usable for this model again."""
        soonest = min(self._benched.get((i, model), 0.0) for i in range(len(self.clients)))
        return max(0.0, soonest - time.monotonic())


class GroqBackend:
    def __init__(
        self,
        model: str,
        pool: GroqKeyPool,
        *,
        temperature: float = 0.8,
        reasoning_effort: str | None = "medium",
        max_completion_tokens: int = 4096,
        structured: bool | None = None,
    ) -> None:
        self.model = model
        self.pool = pool
        self.temperature = temperature
        self.options = model_options(model, reasoning_effort)
        self.max_completion_tokens = max_completion_tokens
        # Groq enforces strict schemas only for some families; elsewhere a schema is
        # best-effort and fails server-side validation more often than plain JSON mode.
        self.structured = supports_strict_schema(model) if structured is None else structured

    async def complete(self, messages: list[dict[str, str]], schema: dict[str, Any]) -> Completion:
        delay = 2.0
        for _ in range(30):
            picked = self.pool.acquire(self.model)
            if picked is None:
                wait = self.pool.wait_time(self.model)
                if wait > MAX_WAIT_S:
                    raise QuotaExhaustedError(
                        f"every Groq key is out of quota for {self.model} "
                        f"for the next {wait / 60:.0f} minutes"
                    )
                await asyncio.sleep(wait + 0.05)
                continue
            index, client = picked
            response_format = (
                {"type": "json_schema", "json_schema": schema} if self.structured else JSON_MODE
            )
            started = time.perf_counter()
            try:
                response = await self._create(
                    client,
                    messages=messages,
                    response_format=response_format,
                    langsmith_extra={
                        "metadata": {
                            "ls_provider": "groq",
                            "ls_model_name": self.model,
                            "key": index + 1,
                        }
                    },
                )
            except groq.RateLimitError as exc:
                text = f"{exc} {_error_body(exc).get('message', '')}"
                wait = retry_after(exc) or parse_wait(text)
                if wait is None:
                    wait = 3600.0 if "per day" in text.lower() else delay
                self.pool.bench(index, self.model, wait)
                delay = min(delay * 2, 30)
                continue
            except (groq.AuthenticationError, groq.PermissionDeniedError):
                self.pool.bench(index, self.model, 24 * 3600)  # this key can't serve this model
                continue
            except groq.BadRequestError as exc:
                if self.structured and schema_unsupported(exc):
                    self.structured = False  # this model can't do schemas; use JSON mode
                    continue
                meta = ActionMeta(model=self.model, latency_ms=_ms(started))
                salvaged = salvage_generation(exc)
                if salvaged is None:
                    raise InvalidMove([rejection_reason(exc)], meta) from exc
                return Completion(content=json.dumps(salvaged), latency_ms=meta.latency_ms)
            except (groq.APIConnectionError, groq.APITimeoutError, groq.InternalServerError):
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)
                continue
            return self._completion(response, _ms(started))
        raise QuotaExhaustedError(f"gave up on {self.model} after repeated rate limits")

    def _completion(self, response: Any, latency_ms: int) -> Completion:
        choice = response.choices[0]
        content = choice.message.content or ""
        if choice.finish_reason == "length" and not content.strip():
            meta = ActionMeta(model=self.model, latency_ms=latency_ms)
            raise InvalidMove(["You ran out of space before answering. Think less, reply."], meta)
        usage = response.usage
        completion_time = getattr(usage, "completion_time", None) if usage else None
        return Completion(
            content=content,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            generation_ms=round(completion_time * 1000) if completion_time else None,
            latency_ms=latency_ms,
        )

    @traceable(
        run_type="llm",
        name="groq.chat.completions",
        process_inputs=lambda inputs: {
            "messages": inputs["messages"],
            "response_format": inputs["response_format"],
        },
        process_outputs=_llm_outputs,
    )
    async def _create(
        self, client: Any, *, messages: list[dict[str, str]], response_format: Any
    ) -> Any:
        return await client.chat.completions.create(
            model=self.model,
            messages=messages,
            response_format=response_format,
            temperature=self.temperature,
            max_completion_tokens=self.max_completion_tokens,
            **self.options,
        )
