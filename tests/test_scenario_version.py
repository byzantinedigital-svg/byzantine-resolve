"""Tests for scenario version validation."""

import pytest
from pydantic import ValidationError

from byzantine_resolve.scenarios.dns_failure import (
    DNS_FAILURE_SCENARIO,
)
from byzantine_resolve.scenarios.scenario_definition import (
    ScenarioDefinition,
)


@pytest.fixture
def scenario_data():
    return DNS_FAILURE_SCENARIO.model_dump()


def test_default_version(scenario_data):
    scenario_data.pop("version")

    scenario = ScenarioDefinition(**scenario_data)

    assert scenario.version == 1


def test_dns_scenario_version():
    assert DNS_FAILURE_SCENARIO.version == 1


@pytest.mark.parametrize(
    "version",
    [1, 2, 100, 2147483647],
)
def test_valid_versions(scenario_data, version):
    scenario_data["version"] = version

    scenario = ScenarioDefinition(**scenario_data)

    assert scenario.version == version


@pytest.mark.parametrize(
    "version",
    [
        0,
        -1,
        -100,
        2147483648,
        1.0,
        1.5,
        "1",
        "v1",
        True,
        False,
        None,
    ],
)
def test_invalid_versions(scenario_data, version):
    scenario_data["version"] = version

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


def test_version_is_immutable():
    with pytest.raises(ValidationError):
        DNS_FAILURE_SCENARIO.version = 2


def test_version_serialization(scenario_data):
    scenario_data["version"] = 3

    scenario = ScenarioDefinition(**scenario_data)

    restored = ScenarioDefinition.model_validate_json(scenario.model_dump_json())

    assert restored.version == 3
    assert restored == scenario


def test_versions_can_coexist(scenario_data):
    scenario_data["version"] = 1
    first = ScenarioDefinition(**scenario_data)

    scenario_data["version"] = 2
    second = ScenarioDefinition(**scenario_data)

    assert first.id == second.id
    assert first.version != second.version
    assert first != second
