"""Configuration from environment variables or a .env file (repo root or backend/)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"
ENV_FILES = (REPO_ROOT / ".env", BACKEND_DIR / ".env")
_GROQ_KEY = re.compile(r"GROQ_API_KEY(?:_(\d+))?")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOUBLE_AGENT_",
        env_file=ENV_FILES,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY")
    )
    #: Comma-separated models, cycled over the six seats. Each model (and each Groq key) has
    #: its own rate limit, so a mixed table is both a better show and more free-tier capacity.
    #: Prefix Gemini models with "gemini/".
    default_models: str = (
        "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b,gemini/gemini-3.5-flash-lite"
    )
    reasoning_effort: Literal["low", "medium", "high"] | None = "low"
    temperature: float = 0.8
    max_completion_tokens: int = 4096
    max_concurrency: int = 3
    games_dir: Path = REPO_ROOT / "data" / "games"
    leaderboard_path: Path = REPO_ROOT / "data" / "leaderboard.json"

    def groq_keys(self) -> list[str]:
        """Every GROQ_API_KEY, GROQ_API_KEY_2, ... from .env files and the environment."""
        values: dict[str, str] = {}
        for path in ENV_FILES:
            if path.exists():
                values.update({k: v for k, v in dotenv_values(path).items() if v})
        values.update({k: v for k, v in os.environ.items() if v})
        numbered = []
        for name, value in values.items():
            match = _GROQ_KEY.fullmatch(name)
            if match:
                numbered.append((int(match.group(1) or 1), value.strip()))
        keys: list[str] = []
        for _, value in sorted(numbered):
            if value not in keys:
                keys.append(value)
        return keys
