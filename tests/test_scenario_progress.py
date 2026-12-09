"""Tests for runtime troubleshooting scenario progress."""

import pytest
from pydantic import ValidationError

from byzantine_resolve.scenarios.dns_failure import (
    DNS_FAILURE_SCENARIO,
)
from byzantine_resolve.scenarios.scenario_progress import (
    ScenarioProgress,
    ScenarioProgressError,
)


@pytest.fixture
def progress():
    return ScenarioProgress(scenario=DNS_FAILURE_SCENARIO)


def action_ids(actions):
    return tuple(action.id for action in actions)


def test_initial_progress(progress):
    assert progress.completed_count == 0
    assert progress.total_count == 6
    assert progress.completion_percentage == 0.0
    assert not progress.is_complete


def test_initial_available_actions(progress):
    assert action_ids(progress.available_actions()) == ("check_ip",)


def test_initial_locked_actions(progress):
    assert len(progress.locked_actions()) == 5


def test_complete_first_action(progress):
    updated = progress.complete_action("check_ip")

    assert updated.completed_action_ids == ("check_ip",)
    assert updated.completed_count == 1
    assert updated.completion_percentage == 16.67


def test_original_progress_is_unchanged(progress):
    updated = progress.complete_action("check_ip")

    assert progress.completed_count == 0
    assert updated.completed_count == 1


def test_first_action_unlocks_two_branches(progress):
    updated = progress.complete_action("check_ip")

    assert action_ids(updated.available_actions()) == (
        "ping_gateway",
        "test_dns",
    )


def test_gateway_unlocks_external_ping(progress):
    updated = progress.complete_action("check_ip")
    updated = updated.complete_action("ping_gateway")

    assert "ping_external" in action_ids(updated.available_actions())


def test_dns_unlocks_alternate_resolver(progress):
    updated = progress.complete_action("check_ip")
    updated = updated.complete_action("test_dns")

    assert "test_alternate_dns" in action_ids(updated.available_actions())


@pytest.mark.parametrize(
    "action_id",
    [
        "ping_gateway",
        "ping_external",
        "test_dns",
        "test_alternate_dns",
        "compare_configuration",
    ],
)
def test_locked_action_cannot_be_completed(progress, action_id):
    with pytest.raises(
        ScenarioProgressError,
        match="prerequisites",
    ):
        progress.complete_action(action_id)


def test_unknown_action_rejected(progress):
    with pytest.raises(
        ScenarioProgressError,
        match="Unknown",
    ):
        progress.complete_action("missing_action")


def test_duplicate_completion_rejected(progress):
    updated = progress.complete_action("check_ip")

    with pytest.raises(
        ScenarioProgressError,
        match="already been completed",
    ):
        updated.complete_action("check_ip")


def test_completed_action_is_not_available(progress):
    updated = progress.complete_action("check_ip")

    assert "check_ip" not in action_ids(updated.available_actions())


def test_completed_action_is_not_locked(progress):
    updated = progress.complete_action("check_ip")

    assert "check_ip" not in action_ids(updated.locked_actions())


def test_final_action_requires_both_branches(progress):
    updated = progress.complete_action("check_ip")
    updated = updated.complete_action("ping_gateway")
    updated = updated.complete_action("ping_external")

    assert "compare_configuration" in action_ids(updated.locked_actions())


def test_dns_branch_alone_is_insufficient(progress):
    updated = progress.complete_action("check_ip")
    updated = updated.complete_action("test_dns")
    updated = updated.complete_action("test_alternate_dns")

    assert "compare_configuration" in action_ids(updated.locked_actions())


@pytest.mark.parametrize(
    "sequence",
    [
        (
            "check_ip",
            "ping_gateway",
            "ping_external",
            "test_dns",
            "test_alternate_dns",
            "compare_configuration",
        ),
        (
            "check_ip",
            "test_dns",
            "test_alternate_dns",
            "ping_gateway",
            "ping_external",
            "compare_configuration",
        ),
        (
            "check_ip",
            "ping_gateway",
            "test_dns",
            "ping_external",
            "test_alternate_dns",
            "compare_configuration",
        ),
    ],
)
def test_multiple_valid_paths(progress, sequence):
    for action_id in sequence:
        progress = progress.complete_action(action_id)

    assert progress.is_complete
    assert progress.completed_count == 6
    assert progress.completion_percentage == 100.0
    assert progress.available_actions() == ()
    assert progress.locked_actions() == ()
    assert progress.completed_action_ids == sequence


def test_final_action_unlocks_after_both_branches(progress):
    for action_id in (
        "check_ip",
        "ping_gateway",
        "ping_external",
        "test_dns",
        "test_alternate_dns",
    ):
        progress = progress.complete_action(action_id)

    assert action_ids(progress.available_actions()) == ("compare_configuration",)

    assert not progress.is_complete


def test_restore_valid_progress():
    restored = ScenarioProgress(
        scenario=DNS_FAILURE_SCENARIO,
        completed_action_ids=(
            "check_ip",
            "test_dns",
        ),
    )

    assert restored.completed_count == 2
    assert restored.completion_percentage == 33.33


@pytest.mark.parametrize(
    "completed",
    [
        ("check_ip", "check_ip"),
        ("missing_action",),
        ("ping_gateway",),
        ("check_ip", "ping_external"),
        ("check_ip", "compare_configuration"),
        ("test_dns", "check_ip"),
    ],
)
def test_invalid_restored_progress_rejected(completed):
    with pytest.raises(ValidationError):
        ScenarioProgress(
            scenario=DNS_FAILURE_SCENARIO,
            completed_action_ids=completed,
        )


def test_progress_is_immutable(progress):
    with pytest.raises(ValidationError):
        progress.completed_action_ids = ("check_ip",)


def test_unknown_progress_field_rejected():
    with pytest.raises(ValidationError):
        ScenarioProgress(
            scenario=DNS_FAILURE_SCENARIO,
            bypass_prerequisites=True,
        )


def test_progress_serialization_round_trip(progress):
    updated = progress.complete_action("check_ip")
    updated = updated.complete_action("test_dns")

    restored = ScenarioProgress.model_validate_json(updated.model_dump_json())

    assert restored == updated
    assert restored.available_actions() == (updated.available_actions())
