"""Integrity tests for the predefined DNS failure scenario."""

import pytest

from byzantine_resolve.models.enums import (
    InvestigationCategory,
    Severity,
)
from byzantine_resolve.scenarios.dns_failure import (
    DNS_FAILURE_SCENARIO,
)
from byzantine_resolve.scenarios.scenario_progress import (
    ScenarioProgress,
)


def test_scenario_identity():
    assert DNS_FAILURE_SCENARIO.id == "dns_failure"
    assert DNS_FAILURE_SCENARIO.category == (InvestigationCategory.IT_SUPPORT)
    assert DNS_FAILURE_SCENARIO.severity == Severity.MEDIUM


def test_scenario_action_count():
    assert len(DNS_FAILURE_SCENARIO.actions) == 6


def test_scenario_hypothesis_count():
    assert len(DNS_FAILURE_SCENARIO.hypotheses) == 4


def test_expected_root_cause():
    assert DNS_FAILURE_SCENARIO.expected_root_cause_id == ("incorrect_dns")


@pytest.mark.parametrize(
    "action_id",
    [
        "check_ip",
        "ping_gateway",
        "ping_external",
        "test_dns",
        "test_alternate_dns",
        "compare_configuration",
    ],
)
def test_required_diagnostic_actions(action_id):
    action = DNS_FAILURE_SCENARIO.get_action(action_id)

    assert action.command
    assert action.simulated_output
    assert action.learning_explanation


@pytest.mark.parametrize(
    "hypothesis_id",
    [
        "invalid_ip",
        "gateway_failure",
        "external_connectivity_failure",
        "incorrect_dns",
    ],
)
def test_required_hypotheses(hypothesis_id):
    hypothesis = DNS_FAILURE_SCENARIO.get_hypothesis(hypothesis_id)

    assert hypothesis.title
    assert hypothesis.description


@pytest.mark.parametrize(
    ("hypothesis_id", "action_id"),
    [
        ("invalid_ip", "check_ip"),
        ("invalid_ip", "ping_gateway"),
        ("invalid_ip", "ping_external"),
        ("gateway_failure", "ping_gateway"),
        ("gateway_failure", "ping_external"),
        ("external_connectivity_failure", "ping_external"),
        ("external_connectivity_failure", "test_alternate_dns"),
    ],
)
def test_expected_contradicting_evidence(
    hypothesis_id,
    action_id,
):
    hypothesis = DNS_FAILURE_SCENARIO.get_hypothesis(hypothesis_id)

    assert action_id in hypothesis.contradicting_action_ids


@pytest.mark.parametrize(
    "action_id",
    [
        "test_dns",
        "test_alternate_dns",
        "compare_configuration",
    ],
)
def test_expected_supporting_evidence(action_id):
    hypothesis = DNS_FAILURE_SCENARIO.get_hypothesis("incorrect_dns")

    assert action_id in hypothesis.supporting_action_ids


def test_root_cause_has_no_contradicting_mappings():
    hypothesis = DNS_FAILURE_SCENARIO.get_hypothesis("incorrect_dns")

    assert hypothesis.contradicting_action_ids == ()


def test_alternative_hypotheses_have_no_supporting_mappings():
    for hypothesis in DNS_FAILURE_SCENARIO.hypotheses:
        if hypothesis.id != "incorrect_dns":
            assert hypothesis.supporting_action_ids == ()


def test_configuration_mismatch_is_present():
    action = DNS_FAILURE_SCENARIO.get_action("compare_configuration")

    assert "192.168.1.1" in action.simulated_output
    assert "192.168.1.250" in action.simulated_output
    assert "Configuration match: No" in action.simulated_output


def test_configured_dns_matches_workstation_settings():
    configuration = DNS_FAILURE_SCENARIO.get_action("check_ip")
    dns_test = DNS_FAILURE_SCENARIO.get_action("test_dns")

    assert "192.168.1.250" in configuration.simulated_output
    assert "192.168.1.250" in dns_test.simulated_output


def test_alternate_dns_command():
    action = DNS_FAILURE_SCENARIO.get_action("test_alternate_dns")

    assert action.command == "nslookup example.com 8.8.8.8"


def test_final_action_requires_both_diagnostic_branches():
    action = DNS_FAILURE_SCENARIO.get_action("compare_configuration")

    assert set(action.prerequisites) == {
        "test_alternate_dns",
        "ping_external",
    }


def test_all_actions_have_evidence_mappings():
    mapped_actions = set()

    for hypothesis in DNS_FAILURE_SCENARIO.hypotheses:
        mapped_actions.update(hypothesis.supporting_action_ids)
        mapped_actions.update(hypothesis.contradicting_action_ids)

    assert mapped_actions == {action.id for action in DNS_FAILURE_SCENARIO.actions}


def test_complete_dns_investigation_path():
    progress = ScenarioProgress(scenario=DNS_FAILURE_SCENARIO)

    for action_id in (
        "check_ip",
        "test_dns",
        "ping_gateway",
        "test_alternate_dns",
        "ping_external",
        "compare_configuration",
    ):
        progress = progress.complete_action(action_id)

    assert progress.is_complete
    assert progress.completion_percentage == 100.0
    assert progress.completed_count == 6
