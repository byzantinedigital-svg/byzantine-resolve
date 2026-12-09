"""Tests for troubleshooting scenario definitions."""

import pytest
from pydantic import ValidationError

from byzantine_resolve.models.enums import (
    InvestigationCategory,
    Severity,
)
from byzantine_resolve.scenarios.diagnostic_action import (
    DiagnosticAction,
)
from byzantine_resolve.scenarios.scenario_definition import (
    ScenarioDefinition,
)


def make_action(action_id, prerequisites=()):
    return DiagnosticAction(
        id=action_id,
        title=f"Diagnostic action {action_id}",
        description="Perform a simulated diagnostic check.",
        command="ipconfig /all",
        simulated_output="Simulated diagnostic output.",
        learning_explanation="Review the diagnostic results.",
        prerequisites=prerequisites,
    )


@pytest.fixture
def scenario_data():
    return {
        "id": "dns_failure",
        "title": "DNS troubleshooting",
        "description": "Investigate a DNS resolution failure.",
        "initial_report": "User cannot access websites.",
        "category": InvestigationCategory.IT_SUPPORT,
        "actions": (
            make_action("check_ip"),
            make_action("check_dns", ("check_ip",)),
        ),
    }


def test_valid_scenario(scenario_data):
    scenario = ScenarioDefinition(**scenario_data)

    assert scenario.id == "dns_failure"
    assert scenario.category == InvestigationCategory.IT_SUPPORT
    assert scenario.severity == Severity.MEDIUM
    assert len(scenario.actions) == 2


def test_custom_severity(scenario_data):
    scenario_data["severity"] = Severity.HIGH

    scenario = ScenarioDefinition(**scenario_data)

    assert scenario.severity == Severity.HIGH


@pytest.mark.parametrize(
    "invalid_id",
    [
        "",
        "DNS_Failure",
        "dns-failure",
        "123dns",
        "dns failure",
        "a" * 101,
    ],
)
def test_invalid_scenario_identifier(scenario_data, invalid_id):
    scenario_data["id"] = invalid_id

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


@pytest.mark.parametrize(
    "field",
    ["title", "description", "initial_report"],
)
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_required_fields(scenario_data, field, value):
    scenario_data[field] = value

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


@pytest.mark.parametrize(
    ("field", "length"),
    [
        ("title", 201),
        ("description", 5001),
        ("initial_report", 5001),
    ],
)
def test_field_length_limits(scenario_data, field, length):
    scenario_data[field] = "a" * length

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


def test_empty_actions_rejected(scenario_data):
    scenario_data["actions"] = ()

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


def test_maximum_actions_accepted(scenario_data):
    scenario_data["actions"] = tuple(make_action(f"action_{i}") for i in range(100))

    scenario = ScenarioDefinition(**scenario_data)

    assert len(scenario.actions) == 100


def test_excessive_actions_rejected(scenario_data):
    scenario_data["actions"] = tuple(make_action(f"action_{i}") for i in range(101))

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


def test_duplicate_action_identifiers(scenario_data):
    scenario_data["actions"] = (
        make_action("check_ip"),
        make_action("check_ip"),
    )

    with pytest.raises(ValidationError, match="Duplicate"):
        ScenarioDefinition(**scenario_data)


def test_unknown_prerequisite(scenario_data):
    scenario_data["actions"] = (make_action("check_dns", ("missing_action",)),)

    with pytest.raises(ValidationError, match="Unknown prerequisite"):
        ScenarioDefinition(**scenario_data)


def test_two_action_cycle(scenario_data):
    scenario_data["actions"] = (
        make_action("action_a", ("action_b",)),
        make_action("action_b", ("action_a",)),
    )

    with pytest.raises(ValidationError, match="Circular"):
        ScenarioDefinition(**scenario_data)


def test_three_action_cycle(scenario_data):
    scenario_data["actions"] = (
        make_action("action_a", ("action_b",)),
        make_action("action_b", ("action_c",)),
        make_action("action_c", ("action_a",)),
    )

    with pytest.raises(ValidationError, match="Circular"):
        ScenarioDefinition(**scenario_data)


def test_disconnected_cycle_rejected(scenario_data):
    scenario_data["actions"] = (
        make_action("independent_action"),
        make_action("action_a", ("action_b",)),
        make_action("action_b", ("action_a",)),
    )

    with pytest.raises(ValidationError, match="Circular"):
        ScenarioDefinition(**scenario_data)


def test_independent_actions(scenario_data):
    scenario_data["actions"] = (
        make_action("check_ip"),
        make_action("check_gateway"),
        make_action("check_dns"),
    )

    scenario = ScenarioDefinition(**scenario_data)

    assert len(scenario.actions) == 3


def test_branching_dependencies(scenario_data):
    scenario_data["actions"] = (
        make_action("check_ip"),
        make_action("check_gateway", ("check_ip",)),
        make_action("check_dns", ("check_ip",)),
        make_action(
            "compare_results",
            ("check_gateway", "check_dns"),
        ),
    )

    scenario = ScenarioDefinition(**scenario_data)

    assert len(scenario.actions) == 4


def test_action_order_does_not_affect_validation(scenario_data):
    scenario_data["actions"] = (
        make_action("check_dns", ("check_ip",)),
        make_action("check_ip"),
    )

    scenario = ScenarioDefinition(**scenario_data)

    assert len(scenario.actions) == 2


def test_get_existing_action(scenario_data):
    scenario = ScenarioDefinition(**scenario_data)

    action = scenario.get_action("check_dns")

    assert action.id == "check_dns"
    assert action.prerequisites == ("check_ip",)


def test_get_unknown_action(scenario_data):
    scenario = ScenarioDefinition(**scenario_data)

    with pytest.raises(LookupError, match="not found"):
        scenario.get_action("missing_action")


def test_unknown_field_rejected(scenario_data):
    scenario_data["execute_commands"] = True

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


def test_scenario_is_immutable(scenario_data):
    scenario = ScenarioDefinition(**scenario_data)

    with pytest.raises(ValidationError):
        scenario.title = "Modified scenario"


def test_whitespace_normalization(scenario_data):
    scenario_data["title"] = "  DNS troubleshooting  "

    scenario = ScenarioDefinition(**scenario_data)

    assert scenario.title == "DNS troubleshooting"
