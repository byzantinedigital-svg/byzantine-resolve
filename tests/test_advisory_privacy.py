"""Tests for structured advisory request sanitization."""

from dataclasses import FrozenInstanceError

import pytest
from pydantic import ValidationError

from byzantine_resolve.advisory_privacy import (
    sanitize_advisory_request,
)
from byzantine_resolve.copilot import (
    AdvisoryRequest,
    DiagnosticOption,
    ObservationContext,
)


def test_sanitizes_question():
    request = AdvisoryRequest(
        question="Contact user@example.com"
    )

    result = sanitize_advisory_request(request)

    assert result.payload.question == "Contact [REDACTED_EMAIL]"
    assert result.replacements == 1
    assert result.contains_sensitive_data is True


def test_sanitizes_reported_problem():
    request = AdvisoryRequest(
        question="Investigate connectivity",
        reported_problem="Connection to 192.168.1.100 failed.",
    )

    result = sanitize_advisory_request(request)

    assert result.payload.reported_problem == (
        "Connection to [REDACTED_IP] failed."
    )


def test_sanitizes_observations():
    request = AdvisoryRequest(
        question="Review observations",
        observations=(
            "password=example-secret",
            "Contact user@example.com",
            "DNS resolution failed.",
        ),
    )

    result = sanitize_advisory_request(request)

    assert result.payload.observations == (
        "[REDACTED_CREDENTIAL]",
        "Contact [REDACTED_EMAIL]",
        "DNS resolution failed.",
    )

    assert result.replacements == 2


@pytest.mark.parametrize(
    "status",
    ["unverified", "confirmed", "contradicted"],
)
def test_preserves_evidence_status(status):
    request = AdvisoryRequest(
        question="Review evidence",
        evidence_context=(
            ObservationContext(
                title="Connection from 192.168.1.100",
                status=status,
            ),
        ),
    )

    result = sanitize_advisory_request(request)
    evidence = result.payload.evidence_context[0]

    assert evidence.title == "Connection from [REDACTED_IP]"
    assert evidence.status == status


def test_sanitizes_diagnostic_title_and_command():
    request = AdvisoryRequest(
        question="Review diagnostic",
        available_actions=(
            DiagnosticOption(
                action_id="check_network",
                title="Test connection to 192.168.1.100",
                command="ping 192.168.1.100",
            ),
        ),
    )

    result = sanitize_advisory_request(request)
    diagnostic = result.payload.available_actions[0]

    assert diagnostic.title == "Test connection to [REDACTED_IP]"
    assert diagnostic.command == "ping [REDACTED_IP]"
    assert diagnostic.reference == "action_1"
    assert result.replacements == 2


def test_original_action_identifiers_are_not_exposed():
    request = AdvisoryRequest(
        question="Review diagnostic",
        available_actions=(
            DiagnosticOption(
                action_id="user@example.com",
                title="Check account",
                command="whoami",
            ),
        ),
        completed_action_ids=("user@example.com",),
    )

    result = sanitize_advisory_request(request)

    assert "user@example.com" not in result.payload.model_dump_json()
    assert result.payload.available_actions[0].reference == "action_1"
    assert result.payload.completed_action_references == ("action_1",)


def test_preserves_action_reference_relationships():
    request = AdvisoryRequest(
        question="Review diagnostics",
        available_actions=(
            DiagnosticOption(
                action_id="check_dns",
                title="Check DNS",
                command="nslookup example.com",
            ),
            DiagnosticOption(
                action_id="check_network",
                title="Check network",
                command="ipconfig",
            ),
        ),
        completed_action_ids=("check_network", "check_dns"),
    )

    result = sanitize_advisory_request(request)

    assert tuple(
        action.reference
        for action in result.payload.available_actions
    ) == ("action_1", "action_2")

    assert result.payload.completed_action_references == (
        "action_2",
        "action_1",
    )


def test_completed_actions_without_available_actions():
    request = AdvisoryRequest(
        question="Review completed actions",
        completed_action_ids=("check_dns", "check_network"),
    )

    result = sanitize_advisory_request(request)

    assert result.payload.available_actions == ()
    assert result.payload.completed_action_references == (
        "action_1",
        "action_2",
    )


def test_original_request_remains_unchanged():
    request = AdvisoryRequest(
        question="Contact user@example.com",
        reported_problem="Host 192.168.1.100 unavailable.",
        observations=("password=example-secret",),
    )

    original = request.model_dump()

    sanitize_advisory_request(request)

    assert request.model_dump() == original


def test_aggregates_redaction_findings():
    request = AdvisoryRequest(
        question="Contact first@example.com",
        reported_problem="Contact second@example.com",
        observations=(
            "192.168.1.100",
            "192.168.1.101",
            "password=example-secret",
        ),
    )

    result = sanitize_advisory_request(request)

    counts = {
        finding.category: finding.count
        for finding in result.findings
    }

    assert counts == {
        "email": 2,
        "ipv4": 2,
        "credential": 1,
    }

    assert result.replacements == 5


def test_clean_request():
    request = AdvisoryRequest(
        question="Check DNS",
        reported_problem="Name resolution failed.",
    )

    result = sanitize_advisory_request(request)

    assert result.payload.question == request.question
    assert result.payload.reported_problem == request.reported_problem
    assert result.replacements == 0
    assert result.findings == ()
    assert result.contains_sensitive_data is False


def test_sanitized_payload_is_immutable():
    result = sanitize_advisory_request(
        AdvisoryRequest(question="Check DNS")
    )

    with pytest.raises(ValidationError):
        result.payload.question = "Modified"


def test_sanitization_result_is_immutable():
    result = sanitize_advisory_request(
        AdvisoryRequest(question="Check DNS")
    )

    with pytest.raises(FrozenInstanceError):
        result.findings = ()


def test_sanitization_is_deterministic():
    request = AdvisoryRequest(
        question="Contact user@example.com",
        completed_action_ids=("check_dns",),
    )

    first = sanitize_advisory_request(request)
    second = sanitize_advisory_request(request)

    assert first == second


def test_serialized_payload_excludes_recognized_secrets():
    request = AdvisoryRequest(
        question="password=example-password",
        reported_problem="Contact user@example.com",
        observations=("Bearer example.token.value",),
        available_actions=(
            DiagnosticOption(
                action_id="private-identifier",
                title="Check 192.168.1.100",
                command="ping 192.168.1.100",
            ),
        ),
    )

    result = sanitize_advisory_request(request)
    serialized = result.payload.model_dump_json()

    for sensitive_value in (
        "example-password",
        "user@example.com",
        "example.token.value",
        "private-identifier",
        "192.168.1.100",
    ):
        assert sensitive_value not in serialized
        assert sensitive_value not in repr(result.findings)
