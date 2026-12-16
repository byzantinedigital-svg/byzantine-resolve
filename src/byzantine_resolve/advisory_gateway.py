"""Authorized entry point for advisory provider execution.

Only the offline demo provider is supported.
No external transmission or command execution is permitted.
"""

from byzantine_resolve.config import Settings
from byzantine_resolve.copilot import (
    AdvisoryRequest,
    AdvisoryResponse,
    DemoProvider,
)
from byzantine_resolve.provider_authorization import (
    ProviderAuthorizationError,
    ProviderType,
    authorize_provider,
)


class AdvisoryGateway:
    """Centralized authorization boundary for advisory execution."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def advise(
        self,
        request: AdvisoryRequest,
        *,
        provider: str | None = None,
    ) -> AdvisoryResponse:
        """Authorize the requested provider before invoking it."""

        requested_provider = (
            self._settings.ai_provider
            if provider is None
            else provider
        )

        authorization = authorize_provider(
            requested_provider,
            self._settings,
        )

        if authorization.authorized is not True:
            raise ProviderAuthorizationError(
                "Advisory provider authorization denied."
            )

        if authorization.external_transmission_allowed is not False:
            raise ProviderAuthorizationError(
                "External transmission is prohibited."
            )

        if authorization.provider is not ProviderType.DEMO:
            raise ProviderAuthorizationError(
                "No authorized provider implementation is available."
            )

        return DemoProvider().advise(request)
