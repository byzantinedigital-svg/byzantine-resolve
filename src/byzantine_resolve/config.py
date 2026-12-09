"""Application configuration and security defaults."""

from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for Byzantine Resolve."""

    model_config = SettingsConfigDict(
        env_prefix="BYZANTINE_",
        extra="forbid",
        frozen=True,
    )

    # Application settings
    app_name: str = "Byzantine Resolve"
    app_version: str = "0.1.0"
    debug: bool = False

    # Local server settings
    host: Literal["127.0.0.1"] = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)

    # Database settings
    database_url: str = "sqlite:///./data/resolve.db"

    # Security restrictions
    local_only: Literal[True] = True
    cloud_ai_enabled: Literal[False] = False
    command_execution_enabled: Literal[False] = False

    # AI provider
    ai_provider: Literal["demo"] = "demo"


settings = Settings()
