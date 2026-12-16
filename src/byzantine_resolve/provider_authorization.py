"""Fail-closed authorization for advisory providers.

Only the offline demo provider is currently authorized.
Sanitization does not grant permission for external transmission.

This module performs no network operations or command execution.
"""

from dataclasses import dataclass
from enum import Enum

from byzantine_resolve.config import Settings


class ProviderType(str, Enum):
    DEMO = "demo"
    OPENAI = "openai"
    GEMINI = "gemini"
    ANTHROPIC = "anthropic"
    OLLAMA = "ollama"


class ProviderAuthorizationError(PermissionError):
    """Raised when an advisory provider is not authorized."""


@dataclass(frozen=True)
class ProviderAuthorization:
    """Immutable provider authorization decision."""

    provider: ProviderType
    authorized: bool
    reason: str
    external_transmission_allowed: bool = False


def authorize_provider(
    provider: str,
    settings: Settings,
) -> ProviderAuthorization:
    """Evaluate provider authorization without invoking the provider."""

    try:
        requested_provider = ProviderType(provider)
    except (ValueError, TypeError):
        raise ProviderAuthorizationError(
            "Unsupported advisory provider."
        ) from None

    if settings.local_only is not True:
        raise ProviderAuthorizationError(
            "Local-only operation is required."
        )

    if settings.cloud_ai_enabled is not False:
        raise ProviderAuthorizationError(
            "Cloud AI is not authorized."
        )

    if settings.command_execution_enabled is not False:
        raise ProviderAuthorizationError(
            "Command execution is not authorized."
        )

    if settings.host != "127.0.0.1":
        raise ProviderAuthorizationError(
            "Loopback binding is required."
        )

    if requested_provider is not ProviderType.DEMO:
        raise ProviderAuthorizationError(
            "Requested advisory provider is disabled."
        )

    if settings.ai_provider != requested_provider.value:
        raise ProviderAuthorizationError(
            "Requested provider does not match application configuration."
        )

    return ProviderAuthorization(
        provider=requested_provider,
        authorized=True,
        reason="Offline demo provider authorized.",
        external_transmission_allowed=False,
    )
