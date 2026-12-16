"""Regression tests for the authorized advisory execution gateway."""

from unittest.mock import patch

import pytest

from byzantine_resolve.advisory_gateway import AdvisoryGateway
from byzantine_resolve.config import Settings
from byzantine_resolve.copilot import AdvisoryRequest, DemoProvider
from byzantine_resolve.provider_authorization import (
    ProviderAuthorization,
    ProviderAuthorizationError,
    ProviderType,
)


@pytest.fixture
def request_data():
    return AdvisoryRequest(
        question="Recommend the next diagnostic action.",
        reported_problem="Unable to resolve domain names.",
    )


def test_gateway_preserves_demo_provider_behavior(request_data):
    expected = DemoProvider().advise(request_data)
    actual = AdvisoryGateway(Settings()).advise(request_data)

    assert actual == expected


def test_gateway_accepts_explicit_demo_provider(request_data):
    gateway = AdvisoryGateway(Settings())

    assert gateway.advise(
        request_data, provider="demo"
    ) == gateway.advise(request_data)


def test_gateway_preserves_original_request(request_data):
    original = request_data.model_dump()

    AdvisoryGateway(Settings()).advise(request_data)

    assert request_data.model_dump() == original


@pytest.mark.parametrize(
    "provider",
    [
        "openai",
        "gemini",
        "anthropic",
        "ollama",
        "unknown",
        "",
        "DEMO",
    ],
)
def test_unauthorized_provider_is_never_constructed(
    request_data, provider
):
    gateway = AdvisoryGateway(Settings())

    with patch(
        "byzantine_resolve.advisory_gateway.DemoProvider"
    ) as demo:
        with pytest.raises(ProviderAuthorizationError):
            gateway.advise(request_data, provider=provider)

        demo.assert_not_called()


@pytest.mark.parametrize(
    "field, value",
    [
        ("local_only", False),
        ("cloud_ai_enabled", True),
        ("command_execution_enabled", True),
        ("host", "0.0.0.0"),
        ("ai_provider", "openai"),
    ],
)
def test_unsafe_configuration_prevents_provider_invocation(
    request_data, field, value
):
    settings = Settings().model_copy(update={field: value})
    gateway = AdvisoryGateway(settings)

    with patch(
        "byzantine_resolve.advisory_gateway.DemoProvider"
    ) as demo:
        with pytest.raises(ProviderAuthorizationError):
            gateway.advise(request_data)

        demo.assert_not_called()


@pytest.mark.parametrize(
    "provider, authorized, external_allowed",
    [
        (ProviderType.DEMO, False, False),
        (ProviderType.DEMO, True, True),
        (ProviderType.OPENAI, True, False),
    ],
)
def test_gateway_rejects_unsafe_authorization_decisions(
    request_data, provider, authorized, external_allowed
):
    decision = ProviderAuthorization(
        provider=provider,
        authorized=authorized,
        reason="Simulated authorization decision.",
        external_transmission_allowed=external_allowed,
    )

    gateway = AdvisoryGateway(Settings())

    with (
        patch(
            "byzantine_resolve.advisory_gateway.authorize_provider",
            return_value=decision,
        ),
        patch(
            "byzantine_resolve.advisory_gateway.DemoProvider"
        ) as demo,
    ):
        with pytest.raises(ProviderAuthorizationError):
            gateway.advise(request_data)

        demo.assert_not_called()


def test_gateway_authorizes_before_constructing_provider(
    request_data
):
    gateway = AdvisoryGateway(Settings())

    with (
        patch(
            "byzantine_resolve.advisory_gateway.authorize_provider",
            side_effect=ProviderAuthorizationError("Denied."),
        ) as authorize,
        patch(
            "byzantine_resolve.advisory_gateway.DemoProvider"
        ) as demo,
    ):
        with pytest.raises(ProviderAuthorizationError):
            gateway.advise(request_data)

        authorize.assert_called_once_with("demo", Settings())
        demo.assert_not_called()


def test_gateway_invokes_authorized_provider_once(request_data):
    expected = DemoProvider().advise(request_data)

    with patch(
        "byzantine_resolve.advisory_gateway.DemoProvider"
    ) as demo:
        demo.return_value.advise.return_value = expected

        result = AdvisoryGateway(Settings()).advise(request_data)

        demo.assert_called_once_with()
        demo.return_value.advise.assert_called_once_with(
            request_data
        )
        assert result == expected


def test_provider_failure_does_not_trigger_fallback(request_data):
    with patch(
        "byzantine_resolve.advisory_gateway.DemoProvider"
    ) as demo:
        demo.return_value.advise.side_effect = RuntimeError(
            "Simulated provider failure."
        )

        with pytest.raises(
            RuntimeError,
            match="Simulated provider failure",
        ):
            AdvisoryGateway(Settings()).advise(request_data)

        demo.assert_called_once_with()
        demo.return_value.advise.assert_called_once_with(
            request_data
        )
