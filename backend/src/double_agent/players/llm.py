"""A model-backed player, independent of the provider.

The player builds the prompt and the strict move schema from its view, asks a Backend for a
completion, and turns the text into a validated move. Providers (see ``providers/``) only deal
with transport: keys, rate limits, schema support and recovering rejected generations.
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from langsmith import traceable
from pydantic import ValidationError

from ..engine import PHASE_ACTION, Action, ActionMeta, PlayerView
from ..prompts import build_messages
from .base import InvalidMove
from .schemas import move_schema

THINK_BLOCK = re.compile(r"<think>.*?</think>", re.DOTALL)


class QuotaExhaustedError(RuntimeError):
    """A provider has no capacity left for a long time (e.g. a daily free-tier cap)."""


@dataclass
class Completion:
    content: str
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    generation_ms: int | None = None
    latency_ms: int | None = None


class Backend(Protocol):
    model: str

    async def complete(
        self, messages: list[dict[str, str]], schema: dict[str, Any]
    ) -> Completion: ...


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


def dump_model(value: Any) -> Any:
    return value.model_dump() if hasattr(value, "model_dump") else value


class LLMPlayer:
    kind = "llm"

    def __init__(self, codename: str, backend: Backend, *, limiter: asyncio.Semaphore) -> None:
        self.codename = codename
        self.backend = backend
        self.limiter = limiter

    async def act(self, view: PlayerView) -> tuple[Action, ActionMeta]:
        return await self._move(
            view,
            langsmith_extra={
                "name": f"{self.codename}: {view.phase.value} (round {view.round})",
                "metadata": {
                    "seat": self.codename,
                    "model": self.backend.model,
                    "role": view.role.value,
                    "round": view.round,
                    "phase": view.phase.value,
                },
            },
        )

    @traceable(run_type="chain", process_inputs=lambda inputs: {"view": dump_model(inputs["view"])})
    async def _move(self, view: PlayerView) -> tuple[Action, ActionMeta]:
        messages = build_messages(view)
        async with self.limiter:
            completion = await self.backend.complete(messages, move_schema(view))
        meta = ActionMeta(
            model=self.backend.model,
            latency_ms=completion.latency_ms,
            prompt_tokens=completion.prompt_tokens,
            completion_tokens=completion.completion_tokens,
            generation_ms=completion.generation_ms,
        )
        if not completion.content.strip():
            raise InvalidMove(["Your reply was empty. Reply with the JSON object."], meta)
        try:
            action = PHASE_ACTION[view.phase].model_validate(extract_json(completion.content))
        except (ValueError, ValidationError) as exc:
            raise InvalidMove(describe_errors(exc), meta) from exc
        return action, meta  # type: ignore[return-value]
