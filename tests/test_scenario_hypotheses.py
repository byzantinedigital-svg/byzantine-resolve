"""Tests for scenario-level hypothesis integration."""

import pytest
from pydantic import ValidationError

from byzantine_resolve.scenarios.dns_failure import (
    DNS_FAILURE_SCENARIO,
)
from byzantine_resolve.scenarios.hypothesis_definition import (
    HypothesisDefinition,
)
from byzantine_resolve.scenarios.scenario_definition import (
    ScenarioDefinition,
)


def make_hypothesis(
    hypothesis_id="incorrect_dns",
    supporting=("compare_configuration",),
    contradicting=(),
):
    return HypothesisDefinition(
        id=hypothesis_id,
        title=f"Hypothesis {hypothesis_id}",
        description="A possible explanation for the reported issue.",
        supporting_action_ids=supporting,
        contradicting_action_ids=contradicting,
    )


@pytest.fixture
def scenario_data():
    data = DNS_FAILURE_SCENARIO.model_dump()
    data["hypotheses"] = ()
    data["expected_root_cause_id"] = None
    return data


def test_scenario_without_hypotheses(scenario_data):
    scenario_data["hypotheses"] = ()
    scenario_data["expected_root_cause_id"] = None

    scenario = ScenarioDefinition(**scenario_data)

    assert scenario.hypotheses == ()
    assert scenario.expected_root_cause_id is None


def test_valid_hypothesis_integration(scenario_data):
    scenario_data["hypotheses"] = (make_hypothesis(),)

    scenario = ScenarioDefinition(**scenario_data)

    assert len(scenario.hypotheses) == 1
    assert scenario.hypotheses[0].id == "incorrect_dns"


def test_multiple_hypotheses(scenario_data):
    scenario_data["hypotheses"] = (
        make_hypothesis(),
        make_hypothesis(
            hypothesis_id="gateway_failure",
            supporting=(),
            contradicting=("ping_gateway",),
        ),
    )

    scenario = ScenarioDefinition(**scenario_data)

    assert len(scenario.hypotheses) == 2


def test_duplicate_hypothesis_identifiers(scenario_data):
    scenario_data["hypotheses"] = (
        make_hypothesis(),
        make_hypothesis(),
    )

    with pytest.raises(
        ValidationError,
        match="Duplicate hypothesis",
    ):
        ScenarioDefinition(**scenario_data)


@pytest.mark.parametrize(
    "field",
    ["supporting_action_ids", "contradicting_action_ids"],
)
def test_unknown_action_reference(scenario_data, field):
    hypothesis = make_hypothesis().model_dump()
    hypothesis[field] = ("missing_action",)

    scenario_data["hypotheses"] = (hypothesis,)

    with pytest.raises(
        ValidationError,
        match="unknown diagnostic actions",
    ):
        ScenarioDefinition(**scenario_data)


def test_valid_expected_root_cause(scenario_data):
    scenario_data["hypotheses"] = (make_hypothesis(),)
    scenario_data["expected_root_cause_id"] = "incorrect_dns"

    scenario = ScenarioDefinition(**scenario_data)

    assert scenario.expected_root_cause_id == "incorrect_dns"


def test_unknown_expected_root_cause(scenario_data):
    scenario_data["hypotheses"] = (make_hypothesis(),)
    scenario_data["expected_root_cause_id"] = "missing_hypothesis"

    with pytest.raises(
        ValidationError,
        match="does not exist",
    ):
        ScenarioDefinition(**scenario_data)


def test_root_cause_without_hypotheses(scenario_data):
    scenario_data["hypotheses"] = ()
    scenario_data["expected_root_cause_id"] = "incorrect_dns"

    with pytest.raises(
        ValidationError,
        match="does not exist",
    ):
        ScenarioDefinition(**scenario_data)


def test_root_cause_requires_supporting_evidence(scenario_data):
    scenario_data["hypotheses"] = (
        make_hypothesis(
            supporting=(),
            contradicting=("ping_gateway",),
        ),
    )

    scenario_data["expected_root_cause_id"] = "incorrect_dns"

    with pytest.raises(
        ValidationError,
        match="requires supporting evidence",
    ):
        ScenarioDefinition(**scenario_data)


def test_hypotheses_without_expected_root_cause(scenario_data):
    scenario_data["hypotheses"] = (make_hypothesis(),)
    scenario_data["expected_root_cause_id"] = None

    scenario = ScenarioDefinition(**scenario_data)

    assert len(scenario.hypotheses) == 1
    assert scenario.expected_root_cause_id is None


def test_get_existing_hypothesis(scenario_data):
    hypothesis = make_hypothesis()
    scenario_data["hypotheses"] = (hypothesis,)

    scenario = ScenarioDefinition(**scenario_data)

    assert scenario.get_hypothesis("incorrect_dns") == hypothesis


def test_get_unknown_hypothesis(scenario_data):
    scenario = ScenarioDefinition(**scenario_data)

    with pytest.raises(
        LookupError,
        match="Hypothesis not found",
    ):
        scenario.get_hypothesis("missing_hypothesis")


@pytest.mark.parametrize(
    "invalid_id",
    [
        "",
        "Incorrect_DNS",
        "incorrect-dns",
        "123dns",
        "incorrect dns",
        "a" * 101,
    ],
)
def test_invalid_root_cause_identifier(
    scenario_data,
    invalid_id,
):
    scenario_data["expected_root_cause_id"] = invalid_id

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


def test_maximum_hypotheses_accepted(scenario_data):
    scenario_data["hypotheses"] = tuple(
        make_hypothesis(hypothesis_id=f"hypothesis_{i}") for i in range(50)
    )

    scenario = ScenarioDefinition(**scenario_data)

    assert len(scenario.hypotheses) == 50


def test_excessive_hypotheses_rejected(scenario_data):
    scenario_data["hypotheses"] = tuple(
        make_hypothesis(hypothesis_id=f"hypothesis_{i}") for i in range(51)
    )

    with pytest.raises(ValidationError):
        ScenarioDefinition(**scenario_data)


def test_integrated_scenario_serialization(scenario_data):
    scenario_data["hypotheses"] = (make_hypothesis(),)
    scenario_data["expected_root_cause_id"] = "incorrect_dns"

    scenario = ScenarioDefinition(**scenario_data)

    restored = ScenarioDefinition.model_validate_json(scenario.model_dump_json())

    assert restored == scenario
    assert restored.expected_root_cause_id == "incorrect_dns"
    assert restored.hypotheses == scenario.hypotheses
    assert restored.actions == scenario.actions
