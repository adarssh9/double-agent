"""Optional LangSmith tracing.

LangSmith reads its settings (LANGSMITH_TRACING, LANGSMITH_API_KEY, LANGSMITH_PROJECT) from the
process environment, so the CLI loads .env into it. Library code and tests never do, so they
never send traces by accident.
"""

from __future__ import annotations

import os

from dotenv import load_dotenv

from .settings import BACKEND_DIR, REPO_ROOT


def setup_tracing(*, enabled: bool = True) -> str | None:
    """Load .env into the environment. Returns the LangSmith project name if tracing is on."""
    for path in (REPO_ROOT / ".env", BACKEND_DIR / ".env"):
        if path.exists():
            load_dotenv(path, override=False)
    if not enabled:
        os.environ["LANGSMITH_TRACING"] = "false"
        return None
    on = os.environ.get("LANGSMITH_TRACING", "").strip().lower() == "true"
    if on and os.environ.get("LANGSMITH_API_KEY"):
        return os.environ.get("LANGSMITH_PROJECT", "default")
    return None


def flush_tracing() -> None:
    """Send any buffered traces before the process exits."""
    try:
        from langchain_core.tracers.langchain import wait_for_all_tracers

        wait_for_all_tracers()
    except Exception:  # tracing must never break a game
        pass
    try:
        from langsmith.run_trees import get_cached_client

        get_cached_client().flush()
    except Exception:
        pass
