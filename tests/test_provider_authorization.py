"""Tests for fail-closed advisory provider authorization."""

from dataclasses import FrozenInstanceError

import pytest

from byzantine_resolve.config import Settings
from byzantine_resolve.provider_authorization import (
    ProviderAuthorizationError,
    ProviderType,
    authorize_provider,
)


def test_demo_provider_is_authorized():
    result = authorize_provider("demo", Settings())

    assert result.provider is ProviderType.DEMO
    assert result.authorized is True
    assert result.external_transmission_allowed is False
    assert result.reason == "Offline demo provider authorized."


@pytest.mark.parametrize(
    "provider",
    ["openai", "gemini", "anthropic", "ollama"],
)
def test_disabled_providers_are_rejected(provider):
    with pytest.raises(
        ProviderAuthorizationError,
        match="Requested advisory provider is disabled",
    ):
        authorize_provider(provider, Settings())


@pytest.mark.parametrize(
    "provider",
    ["", "unknown", "DEMO", " demo ", "custom", "https://example.com"],
)
def test_unsupported_providers_are_rejected(provider):
    with pytest.raises(
        ProviderAuthorizationError,
        match="Unsupported advisory provider",
    ):
        authorize_provider(provider, Settings())


@pytest.mark.parametrize(
    "provider",
    [None, 123, True, [], {}],
)
def test_invalid_provider_types_are_rejected(provider):
    with pytest.raises(ProviderAuthorizationError):
        authorize_provider(provider, Settings())


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("local_only", False, "Local-only operation is required"),
        ("cloud_ai_enabled", True, "Cloud AI is not authorized"),
        (
            "command_execution_enabled",
            True,
            "Command execution is not authorized",
        ),
        ("host", "0.0.0.0", "Loopback binding is required"),
        ("host", "192.168.1.100", "Loopback binding is required"),
        (
            "ai_provider",
            "openai",
            "Requested provider does not match",
        ),
    ],
)
def test_rejects_bypassed_configuration(field, value, message):
    settings = Settings().model_copy(
        update={field: value}
    )

    with pytest.raises(
        ProviderAuthorizationError,
        match=message,
    ):
        authorize_provider("demo", settings)


@pytest.mark.parametrize(
    "field, value",
    [
        ("local_only", 1),
        ("cloud_ai_enabled", 0),
        ("command_execution_enabled", 0),
        ("local_only", None),
        ("cloud_ai_enabled", None),
        ("command_execution_enabled", None),
    ],
)
def test_rejects_non_boolean_security_settings(field, value):
    settings = Settings().model_copy(
        update={field: value}
    )

    with pytest.raises(ProviderAuthorizationError):
        authorize_provider("demo", settings)


def test_authorization_decision_is_immutable():
    result = authorize_provider("demo", Settings())

    with pytest.raises(FrozenInstanceError):
        result.external_transmission_allowed = True


def test_authorization_does_not_modify_configuration():
    settings = Settings()
    original = settings.model_dump()

    authorize_provider("demo", settings)

    assert settings.model_dump() == original


def test_authorization_is_deterministic():
    settings = Settings()

    first = authorize_provider("demo", settings)
    second = authorize_provider("demo", settings)

    assert first == second


def test_error_does_not_expose_sensitive_provider_input():
    sensitive_value = "example-sensitive-provider-token"

    with pytest.raises(ProviderAuthorizationError) as error:
        authorize_provider(sensitive_value, Settings())

    assert sensitive_value not in str(error.value)


def test_authorization_error_is_permission_error():
    assert issubclass(
        ProviderAuthorizationError,
        PermissionError,
    )
