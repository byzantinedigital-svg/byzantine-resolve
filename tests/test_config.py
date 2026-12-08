"""Tests for application configuration and security restrictions."""

import pytest
from pydantic import ValidationError

from byzantine_resolve.config import Settings


def test_secure_defaults():
    """Verify that the application starts with secure defaults."""
    settings = Settings()

    assert settings.local_only is True
    assert settings.cloud_ai_enabled is False
    assert settings.command_execution_enabled is False
    assert settings.ai_provider == "demo"
    assert settings.host == "127.0.0.1"
    assert settings.debug is False


@pytest.mark.parametrize(
    "field, value",
    [
        ("cloud_ai_enabled", True),
        ("command_execution_enabled", True),
        ("local_only", False),
        ("ai_provider", "openai"),
        ("ai_provider", "gemini"),
        ("ai_provider", "anthropic"),
        ("ai_provider", "ollama"),
        ("host", "0.0.0.0"),
    ],
)
def test_reject_unsafe_configuration(field, value):
    """Verify that prohibited settings cannot be enabled."""
    with pytest.raises(ValidationError):
        Settings(**{field: value})


@pytest.mark.parametrize(
    "variable, value",
    [
        ("BYZANTINE_CLOUD_AI_ENABLED", "true"),
        ("BYZANTINE_COMMAND_EXECUTION_ENABLED", "true"),
        ("BYZANTINE_LOCAL_ONLY", "false"),
        ("BYZANTINE_AI_PROVIDER", "openai"),
        ("BYZANTINE_HOST", "0.0.0.0"),
    ],
)
def test_reject_environment_override(monkeypatch, variable, value):
    """Verify that environment variables cannot bypass restrictions."""
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError):
        Settings()


def test_configuration_is_immutable():
    """Verify that configuration cannot be modified at runtime."""
    settings = Settings()

    with pytest.raises(ValidationError):
        settings.cloud_ai_enabled = True


def test_invalid_port():
    """Verify that invalid network ports are rejected."""
    with pytest.raises(ValidationError):
        Settings(port=70000)
