"""An LLM player served by Groq.

Each move is one chat completion constrained by a strict JSON schema (see schemas.py), with
plain JSON mode as a fallback for models that don't support schemas. The reply is validated by
the phase's Pydantic action; anything malformed becomes an InvalidMove whose errors are shown to
the model on retry. Moves and model calls are traced to LangSmith when tracing is enabled.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

import groq
from langsmith import traceable
from pydantic import ValidationError

from ..engine import PHASE_ACTION, Action, ActionMeta, PlayerView
from ..prompts import build_messages
from .base import InvalidMove
from .schemas import move_schema

JSON_MODE = {"type": "json_object"}
THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


class QuotaExhaustedError(RuntimeError):
    """Groq said no more tokens for a long time (e.g. the daily free-tier cap)."""


def extract_json(text: str) -> dict[str, Any]:
    text = THINK_BLOCK.sub("", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        raise ValueError("Your reply did not contain a JSON object.")
    data = json.loads(text[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("Reply with a JSON object, not a list or a value.")
    return data


def describe_errors(exc: Exception) -> list[str]:
    if isinstance(exc, ValidationError):
        out = []
        for err in exc.errors():
            where = ".".join(str(part) for part in err["loc"]) or "reply"
            out.append(f"{where}: {err['msg'].removeprefix('Value error, ')}")
        return out
    if isinstance(exc, json.JSONDecodeError):
        return [f"Your reply was not valid JSON ({exc.msg})."]
    return [str(exc)]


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


def retry_after(exc: groq.APIStatusError) -> float | None:
    try:
        return float(exc.response.headers.get("retry-after", ""))
    except ValueError:
        return None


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


def _dump(value: Any) -> Any:
    return value.model_dump() if hasattr(value, "model_dump") else value


def _llm_outputs(response: Any) -> Any:
    """The completion for LangSmith, with token usage in the shape LangSmith counts."""
    data = _dump(response)
    usage = getattr(response, "usage", None)
    if isinstance(data, dict) and usage is not None:
        data["usage_metadata"] = {
            "input_tokens": usage.prompt_tokens,
            "output_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
        }
    return data


class GroqPlayer:
    kind = "llm"

    def __init__(
        self,
        codename: str,
        model: str,
        client: groq.AsyncGroq,
        *,
        limiter: asyncio.Semaphore,
        temperature: float = 0.8,
        reasoning_effort: str | None = "medium",
        max_completion_tokens: int = 4096,
        structured: bool = True,
    ) -> None:
        self.codename = codename
        self.model = model
        self.client = client
        self.limiter = limiter
        self.temperature = temperature
        self.options = model_options(model, reasoning_effort)
        self.max_completion_tokens = max_completion_tokens
        self.structured = structured

    async def act(self, view: PlayerView) -> tuple[Action, ActionMeta]:
        return await self._move(
            view,
            langsmith_extra={
                "name": f"{self.codename}: {view.phase.value} (round {view.round})",
                "metadata": {
                    "seat": self.codename,
                    "model": self.model,
                    "role": view.role.value,
                    "round": view.round,
                    "phase": view.phase.value,
                },
            },
        )

    @traceable(run_type="chain", process_inputs=lambda inputs: {"view": _dump(inputs["view"])})
    async def _move(self, view: PlayerView) -> tuple[Action, ActionMeta]:
        messages = build_messages(view)
        async with self.limiter:
            try:
                response, latency = await self._complete(messages, view)
            except groq.BadRequestError as exc:
                # The request was rejected, but often the model's answer is inside the error
                # (e.g. gpt-oss wrapping its JSON in a tool call). Recover it if we can.
                meta = ActionMeta(model=self.model)
                salvaged = salvage_generation(exc)
                if salvaged is None:
                    raise InvalidMove([rejection_reason(exc)], meta) from exc
                try:
                    return PHASE_ACTION[view.phase].model_validate(salvaged), meta  # type: ignore[return-value]
                except ValidationError as invalid:
                    raise InvalidMove(describe_errors(invalid), meta) from invalid

        usage = response.usage
        completion_time = getattr(usage, "completion_time", None) if usage else None
        meta = ActionMeta(
            model=self.model,
            latency_ms=latency,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            generation_ms=round(completion_time * 1000) if completion_time else None,
        )
        choice = response.choices[0]
        content = choice.message.content or ""
        if choice.finish_reason == "length" and not content.strip():
            raise InvalidMove(["You ran out of space before answering. Think less, reply."], meta)
        try:
            action = PHASE_ACTION[view.phase].model_validate(extract_json(content))
        except (ValueError, ValidationError) as exc:
            raise InvalidMove(describe_errors(exc), meta) from exc
        return action, meta  # type: ignore[return-value]

    async def _complete(self, messages: list[dict[str, str]], view: PlayerView) -> tuple[Any, int]:
        """One completion, waiting out rate limits. Returns (response, latency of the call)."""
        delay = 2.0
        last: Exception | None = None
        for _ in range(10):
            response_format = (
                {"type": "json_schema", "json_schema": move_schema(view)}
                if self.structured
                else JSON_MODE
            )
            started = time.perf_counter()
            try:
                response = await self._create(
                    messages=messages,
                    response_format=response_format,
                    langsmith_extra={
                        "metadata": {"ls_provider": "groq", "ls_model_name": self.model}
                    },
                )
                return response, round((time.perf_counter() - started) * 1000)
            except groq.BadRequestError as exc:
                if self.structured and schema_unsupported(exc):
                    self.structured = False  # this model can't do schemas; use JSON mode
                    continue
                raise
            except groq.RateLimitError as exc:
                wait = retry_after(exc) or delay
                if "per day" in str(exc).lower() or wait > 120:
                    raise QuotaExhaustedError(
                        f"Groq rate limit for {self.model}: {exc.message}"
                    ) from exc
                last = exc
            except (groq.APIConnectionError, groq.APITimeoutError, groq.InternalServerError) as exc:
                wait, last = delay, exc
            await asyncio.sleep(wait)
            delay = min(delay * 2, 60)
        assert last is not None
        raise last

    @traceable(
        run_type="llm",
        name="groq.chat.completions",
        process_inputs=lambda inputs: {
            "messages": inputs["messages"],
            "response_format": inputs["response_format"],
        },
        process_outputs=_llm_outputs,
    )
    async def _create(self, *, messages: list[dict[str, str]], response_format: Any) -> Any:
        return await self.client.chat.completions.create(
            model=self.model,
            messages=messages,  # type: ignore[arg-type]
            response_format=response_format,
            temperature=self.temperature,
            max_completion_tokens=self.max_completion_tokens,
            **self.options,
        )
