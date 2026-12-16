"""Settings, read from the environment or .env. Unit code calls get_settings()."""

from __future__ import annotations

from datetime import date
from functools import lru_cache
from typing import Annotated

from pydantic import Field, SecretStr, StringConstraints, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

PLACEHOLDER_PASSWORD = "change-me"

Subject = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2,6}$")]


class Settings(BaseSettings):
    # Variables other units own (TODAY_OVERRIDE, ...) are ignored until they add them.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    ollama_host: str = "http://localhost:11434"
    agent_model: str = "qwen3:8b"
    router_model: str = "llama3.2:3b"
    ollama_num_ctx: int = Field(8192, ge=2048)
    model_timeout_s: float = Field(120.0, gt=0)

    # Pinned to one commit, so every machine embeds text the same way.
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_revision: str = Field(
        "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", pattern=r"^[0-9a-f]{40}$"
    )

    course_term: str = Field("FA26", pattern=r"^(FA|WI|SP|SU)\d{2}$")
    subjects: Annotated[tuple[Subject, ...], NoDecode, Field(min_length=1)] = ("CS",)
    # Replaces the week-one anchor that the seed works out from the lecture dates.
    term_start: date | None = None
    derive_confidence_threshold: float = Field(0.8, ge=0, le=1)
    topic_tags: Annotated[tuple[str, ...], NoDecode] = (
        "ml", "ai", "systems", "theory", "security", "graphics", "hci", "pl", "data",
    )  # fmt: skip
    router_confidence_threshold: float = Field(0.6, ge=0, le=1)
    # FR-PLN-04: the weight of the workload penalty for "nothing too heavy". Used by the solver
    # once the workload signal exists (U1 and U2 Tier 2); until then it has no effect.
    workload_penalty_weight: int = Field(20, ge=0, le=1000)
    solver_time_limit_s: float = Field(5.0, gt=0, le=60)
    default_credit_range: str = Field("12-18", pattern=r"^\d{1,2}-\d{1,2}$")
    rewrite_enabled: bool = True
    # The trace viewer is for the team only (DEC-46): off, students never see it; on, it shows
    # every session's requests on this computer.
    developer_mode: bool = False

    postgres_password: SecretStr = SecretStr("")
    database_url: SecretStr = SecretStr("")

    @field_validator("topic_tags", mode="before")
    @classmethod
    def _split_tags(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(tag.strip().lower() for tag in value.split(",") if tag.strip())
        return value

    @field_validator("subjects", mode="before")
    @classmethod
    def _split_subjects(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(s.strip().upper() for s in value.split(",") if s.strip())
        return value

    @field_validator("term_start", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        return None if value == "" else value

    @model_validator(mode="after")
    def _refuse_placeholder_password(self) -> Settings:
        password = self.postgres_password.get_secret_value()
        in_url = f":{PLACEHOLDER_PASSWORD}@" in self.database_url.get_secret_value()
        if password in ("", PLACEHOLDER_PASSWORD) or in_url:
            raise ValueError("Set your own POSTGRES_PASSWORD in .env before starting CoursePilot.")
        return self

    @property
    def credit_bounds(self) -> tuple[int, int]:
        low, high = self.default_credit_range.split("-")
        return int(low), int(high)


@lru_cache
def get_settings() -> Settings:
    return Settings()
