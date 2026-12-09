from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="RELILAB_", env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8",
        env_ignore_empty=True, extra="ignore",
    )

    mode: Literal["production", "demo"] = "production"
    llm_api_key: SecretStr | None = None
    llm_base_url: AnyHttpUrl = Field(default="https://api.deepseek.com")
    llm_model: str = "deepseek-flash"
    llm_timeout_seconds: float = Field(default=12, gt=0, le=60)
    llm_max_retries: int = Field(default=1, ge=0, le=2)
    engine_factory: str | None = None
    audit_path: Path = PROJECT_ROOT / "logs" / "audit.log"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")

    @field_validator("cors_origins")
    @classmethod
    def explicit_origins(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        if "*" in values:
            raise ValueError("Provide explicit frontend origins.")
        return values
