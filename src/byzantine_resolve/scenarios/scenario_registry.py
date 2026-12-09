"""Version-aware registry for predefined troubleshooting scenarios."""

from collections.abc import Iterable
from types import MappingProxyType

from byzantine_resolve.scenarios.additional import ADDITIONAL_SCENARIOS
from byzantine_resolve.scenarios.dns_failure import (
    DNS_FAILURE_SCENARIO,
)
from byzantine_resolve.scenarios.scenario_definition import (
    ScenarioDefinition,
)


class ScenarioRegistryError(LookupError):
    """Raised when a requested scenario cannot be found."""


class ScenarioRegistry:
    """Maintain a read-only collection of scenario definitions."""

    def __init__(
        self,
        scenarios: Iterable[ScenarioDefinition],
    ) -> None:
        definitions: dict[tuple[str, int], ScenarioDefinition] = {}

        for scenario in scenarios:
            key = (scenario.id, scenario.version)

            if key in definitions:
                raise ValueError(
                    f"Duplicate scenario definition: {scenario.id} version {scenario.version}"
                )

            definitions[key] = scenario

        self._definitions = MappingProxyType(definitions)

    def get(
        self,
        scenario_id: str,
        version: int | None = None,
    ) -> ScenarioDefinition:
        """Retrieve an exact version or the latest version."""

        if version is not None:
            if type(version) is not int or version < 1:
                raise ValueError("Scenario version must be a positive integer.")

            key = (scenario_id, version)

            if key not in self._definitions:
                raise ScenarioRegistryError(f"Scenario not found: {scenario_id} version {version}")

            return self._definitions[key]

        versions = self.available_versions(scenario_id)

        return self._definitions[(scenario_id, versions[-1])]

    def available_versions(
        self,
        scenario_id: str,
    ) -> tuple[int, ...]:
        """Return registered versions in ascending order."""

        versions = tuple(
            sorted(
                version
                for registered_id, version in self._definitions
                if registered_id == scenario_id
            )
        )

        if not versions:
            raise ScenarioRegistryError(f"Scenario not found: {scenario_id}")

        return versions

    def list_all(self) -> tuple[ScenarioDefinition, ...]:
        """Return every registered scenario version."""

        return tuple(self._definitions[key] for key in sorted(self._definitions))

    def list_latest(self) -> tuple[ScenarioDefinition, ...]:
        """Return the latest version of each scenario."""

        scenario_ids = sorted({scenario_id for scenario_id, _ in self._definitions})

        return tuple(self.get(scenario_id) for scenario_id in scenario_ids)


DEFAULT_SCENARIO_REGISTRY = ScenarioRegistry(
    scenarios=(DNS_FAILURE_SCENARIO, *ADDITIONAL_SCENARIOS),
)
