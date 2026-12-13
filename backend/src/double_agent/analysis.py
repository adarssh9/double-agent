"""Per-seat statistics for a finished game: lies, detective skill, rule breaks, speed."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from .engine import GameState, Role, Spoke


class SeatSummary(BaseModel):
    codename: str
    model: str
    role: Role
    claims: int
    lies: int
    safe_lies: int
    #: Operatives only: mean suspicion on the real Double Agents minus mean suspicion on other
    #: Operatives in their last TALK turn. Ranges -10..10; higher means a better read.
    detective: float | None
    rejected: int
    fallbacks: int
    calls: int
    prompt_tokens: int
    completion_tokens: int
    avg_latency_ms: int | None
    tokens_per_second: float | None
    #: "generation": the provider's own timing (excludes network and queueing);
    #: "latency": wall-clock time per call, for providers that don't report timing.
    speed_source: Literal["generation", "latency"] | None = None


def detective_score(state: GameState, seat: str) -> float | None:
    if state.roles[seat] is not Role.OPERATIVE:
        return None
    last = next((s for s in reversed(state.speeches) if s.seat == seat and s.suspicion), None)
    if last is None:
        return None
    doubles = [n for n, s in last.suspicion.items() if state.roles[n] is Role.DOUBLE_AGENT]
    operatives = [n for n, s in last.suspicion.items() if state.roles[n] is Role.OPERATIVE]
    if not doubles or not operatives:
        return None
    on_doubles = sum(last.suspicion[n] for n in doubles) / len(doubles)
    on_operatives = sum(last.suspicion[n] for n in operatives) / len(operatives)
    return round(on_doubles - on_operatives, 2)


def summarize(state: GameState) -> list[SeatSummary]:
    out: list[SeatSummary] = []
    for seat in state.seats:
        name = seat.codename
        actions = [e for e in state.actions if e.seat == name]
        rejections = [e for e in state.rejections if e.seat == name]
        metas = [e.meta for e in actions if not e.meta.fallback] + [e.meta for e in rejections]
        llm_metas = [m for m in metas if m.latency_ms is not None]
        speeches = [e for e in actions if isinstance(e, Spoke)]
        completion = sum(m.completion_tokens or 0 for m in llm_metas)
        latency = sum(m.latency_ms or 0 for m in llm_metas)
        # Prefer the provider's own generation time: it excludes network and queueing.
        timed = [m for m in llm_metas if m.generation_ms and m.completion_tokens]
        gen_tokens = sum(m.completion_tokens or 0 for m in timed)
        gen_ms = sum(m.generation_ms or 0 for m in timed)
        speed: float | None = None
        source: Literal["generation", "latency"] | None = None
        if gen_ms:
            speed, source = round(gen_tokens / (gen_ms / 1000), 1), "generation"
        elif latency:
            speed, source = round(completion / (latency / 1000), 1), "latency"
        out.append(
            SeatSummary(
                codename=name,
                model=seat.model,
                role=state.roles[name],
                claims=len(state.claims[name]),
                lies=sum(s.lie is not None for s in speeches),
                safe_lies=sum(s.lie == "safe" for s in speeches),
                detective=detective_score(state, name),
                rejected=len(rejections),
                fallbacks=sum(e.meta.fallback for e in actions),
                calls=len(llm_metas),
                prompt_tokens=sum(m.prompt_tokens or 0 for m in llm_metas),
                completion_tokens=completion,
                avg_latency_ms=round(latency / len(llm_metas)) if llm_metas else None,
                tokens_per_second=speed,
                speed_source=source,
            )
        )
    return out
