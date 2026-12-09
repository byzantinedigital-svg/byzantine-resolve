"""Tests for the version-aware scenario registry."""

import pytest

from byzantine_resolve.scenarios.dns_failure import (
    DNS_FAILURE_SCENARIO,
)
from byzantine_resolve.scenarios.scenario_definition import (
    ScenarioDefinition,
)
from byzantine_resolve.scenarios.scenario_registry import (
    DEFAULT_SCENARIO_REGISTRY,
    ScenarioRegistry,
    ScenarioRegistryError,
)


def make_scenario(version=1, scenario_id="dns_failure"):
    data = DNS_FAILURE_SCENARIO.model_dump()
    data["version"] = version
    data["id"] = scenario_id

    return ScenarioDefinition(**data)


@pytest.fixture
def registry():
    return ScenarioRegistry(
        scenarios=(
            make_scenario(version=1),
            make_scenario(version=3),
            make_scenario(version=2),
        )
    )


def test_default_registry_contains_dns_scenario():
    assert DEFAULT_SCENARIO_REGISTRY.get("dns_failure") == DNS_FAILURE_SCENARIO


def test_default_registry_version():
    assert DEFAULT_SCENARIO_REGISTRY.available_versions("dns_failure") == (1,)


def test_latest_version_selected(registry):
    assert registry.get("dns_failure").version == 3


@pytest.mark.parametrize("version", [1, 2, 3])
def test_exact_version_retrieval(registry, version):
    assert (
        registry.get(
            "dns_failure",
            version,
        ).version
        == version
    )


def test_available_versions_sorted(registry):
    assert registry.available_versions("dns_failure") == (1, 2, 3)


def test_duplicate_definition_rejected():
    with pytest.raises(
        ValueError,
        match="Duplicate scenario definition",
    ):
        ScenarioRegistry(
            scenarios=(
                make_scenario(),
                make_scenario(),
            )
        )


def test_unknown_scenario_rejected(registry):
    with pytest.raises(ScenarioRegistryError):
        registry.get("missing_scenario")


def test_unknown_exact_scenario_rejected(registry):
    with pytest.raises(ScenarioRegistryError):
        registry.get("missing_scenario", 1)


def test_missing_version_rejected(registry):
    with pytest.raises(
        ScenarioRegistryError,
        match="version 99",
    ):
        registry.get("dns_failure", 99)


def test_missing_historical_version_not_substituted():
    registry = ScenarioRegistry(scenarios=(make_scenario(version=2),))

    with pytest.raises(ScenarioRegistryError):
        registry.get("dns_failure", 1)


def test_unknown_available_versions_rejected(registry):
    with pytest.raises(ScenarioRegistryError):
        registry.available_versions("missing_scenario")


@pytest.mark.parametrize(
    "version",
    [0, -1, True, False, 1.0, "1", "latest"],
)
def test_invalid_version_rejected(registry, version):
    with pytest.raises(
        ValueError,
        match="positive integer",
    ):
        registry.get("dns_failure", version)


def test_list_all_versions(registry):
    assert tuple(scenario.version for scenario in registry.list_all()) == (1, 2, 3)


def test_list_latest_version(registry):
    latest = registry.list_latest()

    assert len(latest) == 1
    assert latest[0].version == 3


def test_multiple_scenario_identifiers():
    registry = ScenarioRegistry(
        scenarios=(
            make_scenario(version=2),
            make_scenario(
                version=1,
                scenario_id="windows_performance",
            ),
        )
    )

    assert len(registry.list_latest()) == 2
    assert registry.get("dns_failure").version == 2
    assert registry.get("windows_performance").version == 1


def test_list_latest_sorted_by_identifier():
    registry = ScenarioRegistry(
        scenarios=(
            make_scenario(scenario_id="z_scenario"),
            make_scenario(scenario_id="a_scenario"),
        )
    )

    assert tuple(scenario.id for scenario in registry.list_latest()) == ("a_scenario", "z_scenario")


def test_empty_registry():
    registry = ScenarioRegistry(scenarios=())

    assert registry.list_all() == ()
    assert registry.list_latest() == ()


def test_empty_registry_lookup_rejected():
    registry = ScenarioRegistry(scenarios=())

    with pytest.raises(ScenarioRegistryError):
        registry.get("dns_failure")


def test_registry_accepts_generator():
    registry = ScenarioRegistry(
        scenarios=(make_scenario(version=version) for version in range(1, 4))
    )

    assert registry.available_versions("dns_failure") == (1, 2, 3)


def test_original_collection_changes_do_not_affect_registry():
    scenarios = [make_scenario()]
    registry = ScenarioRegistry(scenarios=scenarios)

    scenarios.append(make_scenario(version=2))

    assert registry.available_versions("dns_failure") == (1,)


def test_registry_mapping_is_read_only(registry):
    with pytest.raises(TypeError):
        registry._definitions[("dns_failure", 4)] = make_scenario(version=4)


def test_latest_version_does_not_replace_historical_version(
    registry,
):
    historical = registry.get("dns_failure", 1)
    latest = registry.get("dns_failure")

    assert historical.version == 1
    assert latest.version == 3
    assert historical != latest
    assert registry.get("dns_failure", 1) == historical
