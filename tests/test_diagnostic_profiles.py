import pytest
from pydantic import ValidationError

from byzantine_resolve.diagnostic_profiles import (
    DiagnosticProfile,
    evidence_gap_score,
    get_diagnostic_profile,
)
from byzantine_resolve.scenarios.additional import ADDITIONAL_SCENARIOS
from byzantine_resolve.scenarios.dns_failure import DNS_FAILURE_SCENARIO

ALL_ACTIONS = tuple(
    action
    for scenario in (DNS_FAILURE_SCENARIO, *ADDITIONAL_SCENARIOS)
    for action in scenario.actions
)


@pytest.mark.parametrize(
    "action",
    ALL_ACTIONS,
    ids=[action.id for action in ALL_ACTIONS],
)
def test_all_scenario_actions_have_profiles(action):
    profile = get_diagnostic_profile(action.id)

    assert profile is not None
    assert 0 <= profile.information_value <= 30
    assert 0 <= profile.efficiency <= 10
    assert profile.area


def test_unknown_action_has_no_profile():
    assert get_diagnostic_profile("unknown_action") is None


def test_unknown_action_has_no_gap_score():
    assert evidence_gap_score("unknown_action", ()) == 0


def test_unexplored_area_receives_full_gap_score():
    assert evidence_gap_score("test_dns", ("check_ip",)) == 20


def test_previously_explored_area_receives_partial_score():
    assert (
        evidence_gap_score(
            "test_alternate_dns",
            ("check_ip", "test_dns"),
        )
        == 10
    )


def test_unknown_completed_action_does_not_create_coverage():
    assert evidence_gap_score("test_dns", ("unknown_action",)) == 20


def test_empty_history_receives_full_gap_score():
    assert evidence_gap_score("check_ip", ()) == 20


def test_profile_is_immutable():
    profile = get_diagnostic_profile("check_ip")

    with pytest.raises(ValidationError):
        profile.efficiency = 1


@pytest.mark.parametrize(
    ("information", "efficiency"),
    [
        (31, 10),
        (30, 11),
        (-1, 10),
        (30, -1),
        (True, 10),
    ],
)
def test_invalid_profile_scores(information, efficiency):
    with pytest.raises(ValidationError):
        DiagnosticProfile(
            area="test",
            information_value=information,
            efficiency=efficiency,
        )


def test_correlation_has_high_information_value():
    profile = get_diagnostic_profile("correlation")

    assert profile.information_value == 30
    assert profile.efficiency == 4
