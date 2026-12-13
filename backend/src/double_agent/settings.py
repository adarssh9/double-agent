"""Configuration from environment variables or a .env file (repo root or backend/)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = REPO_ROOT / "backend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOUBLE_AGENT_",
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    groq_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("GROQ_API_KEY", "DOUBLE_AGENT_GROQ_API_KEY")
    )
    #: Comma-separated models, cycled over the six seats. Each Groq model has its own rate
    #: limit, so a mixed table is both a better show and three times the free-tier throughput.
    default_models: str = "openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b"
    reasoning_effort: Literal["low", "medium", "high"] | None = "low"
    temperature: float = 0.8
    max_completion_tokens: int = 4096
    max_concurrency: int = 3
    games_dir: Path = REPO_ROOT / "data" / "games"
