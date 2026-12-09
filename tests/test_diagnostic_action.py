"""Tests for validated diagnostic action definitions."""

import pytest
from pydantic import ValidationError

from byzantine_resolve.scenarios.diagnostic_action import (
    DiagnosticAction,
)


@pytest.fixture
def action_data():
    return {
        "id": "check_dns",
        "title": "Check DNS configuration",
        "description": "Inspect network adapter settings.",
        "command": "ipconfig /all",
        "simulated_output": "DNS Servers: 192.168.1.250",
        "learning_explanation": "Identify configured DNS servers.",
    }


def test_valid_diagnostic_action(action_data):
    action = DiagnosticAction(**action_data)

    assert action.id == "check_dns"
    assert action.command == "ipconfig /all"
    assert action.prerequisites == ()


def test_valid_prerequisites(action_data):
    action_data["prerequisites"] = (
        "check_ip",
        "check_gateway",
    )

    action = DiagnosticAction(**action_data)

    assert action.prerequisites == (
        "check_ip",
        "check_gateway",
    )


@pytest.mark.parametrize(
    "invalid_id",
    [
        "",
        "Check_DNS",
        "check-dns",
        "123dns",
        "check dns",
        "a" * 101,
    ],
)
def test_invalid_action_identifier(action_data, invalid_id):
    action_data["id"] = invalid_id

    with pytest.raises(ValidationError):
        DiagnosticAction(**action_data)


@pytest.mark.parametrize(
    "field",
    [
        "title",
        "description",
        "command",
        "simulated_output",
        "learning_explanation",
    ],
)
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_required_fields(action_data, field, value):
    action_data[field] = value

    with pytest.raises(ValidationError):
        DiagnosticAction(**action_data)


@pytest.mark.parametrize(
    ("field", "length"),
    [
        ("title", 201),
        ("description", 2001),
        ("command", 501),
        ("simulated_output", 20001),
        ("learning_explanation", 5001),
    ],
)
def test_field_length_limits(action_data, field, length):
    action_data[field] = "a" * length

    with pytest.raises(ValidationError):
        DiagnosticAction(**action_data)


def test_self_referencing_prerequisite(action_data):
    action_data["prerequisites"] = ("check_dns",)

    with pytest.raises(ValidationError, match="require itself"):
        DiagnosticAction(**action_data)


def test_duplicate_prerequisites(action_data):
    action_data["prerequisites"] = (
        "check_ip",
        "check_ip",
    )

    with pytest.raises(ValidationError, match="Duplicate"):
        DiagnosticAction(**action_data)


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_prerequisite(action_data, value):
    action_data["prerequisites"] = (value,)

    with pytest.raises(ValidationError):
        DiagnosticAction(**action_data)


def test_unknown_field_rejected(action_data):
    action_data["execute_command"] = True

    with pytest.raises(ValidationError):
        DiagnosticAction(**action_data)


def test_action_is_immutable(action_data):
    action = DiagnosticAction(**action_data)

    with pytest.raises(ValidationError):
        action.command = "different command"


def test_whitespace_normalization(action_data):
    action_data["title"] = "  Check DNS configuration  "

    action = DiagnosticAction(**action_data)

    assert action.title == "Check DNS configuration"


def test_simulated_output_preserves_internal_lines(action_data):
    output = "IPv4 Address: 192.168.1.105\nDefault Gateway: 192.168.1.1\nDNS Servers: 192.168.1.250"

    action_data["simulated_output"] = output

    action = DiagnosticAction(**action_data)

    assert action.simulated_output == output
