"""Tests for scenario hypothesis definitions."""

import pytest
from pydantic import ValidationError

from byzantine_resolve.scenarios.hypothesis_definition import (
    HypothesisDefinition,
)


@pytest.fixture
def hypothesis_data():
    return {
        "id": "incorrect_dns",
        "title": "Incorrect DNS configuration",
        "description": "The workstation uses an incorrect DNS server.",
        "supporting_action_ids": (
            "test_dns",
            "compare_configuration",
        ),
    }


def test_valid_hypothesis(hypothesis_data):
    hypothesis = HypothesisDefinition(**hypothesis_data)

    assert hypothesis.id == "incorrect_dns"
    assert hypothesis.supporting_action_ids == (
        "test_dns",
        "compare_configuration",
    )
    assert hypothesis.contradicting_action_ids == ()


def test_contradicting_evidence_only(hypothesis_data):
    hypothesis_data["supporting_action_ids"] = ()
    hypothesis_data["contradicting_action_ids"] = ("test_alternate_dns",)

    hypothesis = HypothesisDefinition(**hypothesis_data)

    assert hypothesis.supporting_action_ids == ()
    assert hypothesis.contradicting_action_ids == ("test_alternate_dns",)


def test_mixed_evidence_mappings(hypothesis_data):
    hypothesis_data["contradicting_action_ids"] = ("check_ip",)

    hypothesis = HypothesisDefinition(**hypothesis_data)

    assert len(hypothesis.supporting_action_ids) == 2
    assert len(hypothesis.contradicting_action_ids) == 1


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
def test_invalid_hypothesis_identifier(
    hypothesis_data,
    invalid_id,
):
    hypothesis_data["id"] = invalid_id

    with pytest.raises(ValidationError):
        HypothesisDefinition(**hypothesis_data)


@pytest.mark.parametrize(
    "field",
    ["title", "description"],
)
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_required_fields(
    hypothesis_data,
    field,
    value,
):
    hypothesis_data[field] = value

    with pytest.raises(ValidationError):
        HypothesisDefinition(**hypothesis_data)


@pytest.mark.parametrize(
    ("field", "length"),
    [
        ("title", 201),
        ("description", 5001),
    ],
)
def test_field_length_limits(
    hypothesis_data,
    field,
    length,
):
    hypothesis_data[field] = "a" * length

    with pytest.raises(ValidationError):
        HypothesisDefinition(**hypothesis_data)


def test_missing_evidence_mappings(hypothesis_data):
    hypothesis_data["supporting_action_ids"] = ()
    hypothesis_data["contradicting_action_ids"] = ()

    with pytest.raises(
        ValidationError,
        match="at least one evidence mapping",
    ):
        HypothesisDefinition(**hypothesis_data)


def test_duplicate_supporting_actions(hypothesis_data):
    hypothesis_data["supporting_action_ids"] = (
        "test_dns",
        "test_dns",
    )

    with pytest.raises(
        ValidationError,
        match="Duplicate supporting",
    ):
        HypothesisDefinition(**hypothesis_data)


def test_duplicate_contradicting_actions(hypothesis_data):
    hypothesis_data["contradicting_action_ids"] = (
        "check_ip",
        "check_ip",
    )

    with pytest.raises(
        ValidationError,
        match="Duplicate contradicting",
    ):
        HypothesisDefinition(**hypothesis_data)


def test_overlapping_evidence_mappings(hypothesis_data):
    hypothesis_data["contradicting_action_ids"] = ("test_dns",)

    with pytest.raises(
        ValidationError,
        match="both support and contradict",
    ):
        HypothesisDefinition(**hypothesis_data)


@pytest.mark.parametrize(
    "field",
    [
        "supporting_action_ids",
        "contradicting_action_ids",
    ],
)
@pytest.mark.parametrize("value", ["", "   "])
def test_empty_action_identifiers(
    hypothesis_data,
    field,
    value,
):
    hypothesis_data[field] = (value,)

    with pytest.raises(
        ValidationError,
        match="cannot be empty",
    ):
        HypothesisDefinition(**hypothesis_data)


def test_unknown_field_rejected(hypothesis_data):
    hypothesis_data["automatically_confirm"] = True

    with pytest.raises(ValidationError):
        HypothesisDefinition(**hypothesis_data)


def test_hypothesis_is_immutable(hypothesis_data):
    hypothesis = HypothesisDefinition(**hypothesis_data)

    with pytest.raises(ValidationError):
        hypothesis.title = "Modified hypothesis"


def test_whitespace_normalization(hypothesis_data):
    hypothesis_data["title"] = "  Incorrect DNS configuration  "

    hypothesis = HypothesisDefinition(**hypothesis_data)

    assert hypothesis.title == "Incorrect DNS configuration"


def test_serialization_round_trip(hypothesis_data):
    hypothesis = HypothesisDefinition(**hypothesis_data)

    restored = HypothesisDefinition.model_validate_json(hypothesis.model_dump_json())

    assert restored == hypothesis
