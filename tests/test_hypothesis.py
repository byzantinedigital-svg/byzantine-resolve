"""Automated tests for hypothesis integrity."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from byzantine_resolve.models.enums import HypothesisStatus
from byzantine_resolve.models.hypothesis import Hypothesis


@pytest.fixture
def hypothesis_data():
    return {
        "investigation_id": uuid4(),
        "title": "DNS server failure",
        "description": "The configured DNS server may be unavailable.",
    }


def test_hypothesis_defaults(hypothesis_data):
    hypothesis = Hypothesis(**hypothesis_data)

    assert hypothesis.status == HypothesisStatus.PROPOSED
    assert hypothesis.supporting_evidence_ids == ()
    assert hypothesis.contradicting_evidence_ids == ()
    assert hypothesis.resolved_by is None


@pytest.mark.parametrize(
    "status",
    [
        HypothesisStatus.SUPPORTED,
        HypothesisStatus.CONFIRMED,
        HypothesisStatus.ELIMINATED,
    ],
)
def test_reject_missing_evidence(hypothesis_data, status):
    with pytest.raises(ValidationError):
        Hypothesis(
            **hypothesis_data,
            status=status,
            resolved_by="Human investigator",
            resolution_notes="Reviewed diagnostic results.",
            resolved_at=datetime.now(UTC),
        )


def test_supported_hypothesis(hypothesis_data):
    hypothesis = Hypothesis(
        **hypothesis_data,
        status=HypothesisStatus.SUPPORTED,
        supporting_evidence_ids=(uuid4(),),
    )

    assert hypothesis.status == HypothesisStatus.SUPPORTED


@pytest.mark.parametrize(
    "status, evidence_field",
    [
        (
            HypothesisStatus.CONFIRMED,
            "supporting_evidence_ids",
        ),
        (
            HypothesisStatus.ELIMINATED,
            "contradicting_evidence_ids",
        ),
    ],
)
def test_valid_resolution(hypothesis_data, status, evidence_field):
    hypothesis_data[evidence_field] = (uuid4(),)

    hypothesis = Hypothesis(
        **hypothesis_data,
        status=status,
        resolved_by="Human investigator",
        resolution_notes="Reviewed diagnostic evidence.",
        resolved_at=datetime.now(UTC),
    )

    assert hypothesis.status == status


@pytest.mark.parametrize(
    "missing_field",
    ["resolved_by", "resolution_notes", "resolved_at"],
)
def test_missing_resolution_details(hypothesis_data, missing_field):
    hypothesis_data.update(
        status=HypothesisStatus.CONFIRMED,
        supporting_evidence_ids=(uuid4(),),
        resolved_by="Human investigator",
        resolution_notes="Reviewed diagnostic evidence.",
        resolved_at=datetime.now(UTC),
    )

    hypothesis_data.pop(missing_field)

    with pytest.raises(ValidationError):
        Hypothesis(**hypothesis_data)


def test_conflicting_evidence(hypothesis_data):
    evidence_id = uuid4()

    with pytest.raises(ValidationError):
        Hypothesis(
            **hypothesis_data,
            supporting_evidence_ids=(evidence_id,),
            contradicting_evidence_ids=(evidence_id,),
        )


@pytest.mark.parametrize(
    "field",
    ["supporting_evidence_ids", "contradicting_evidence_ids"],
)
def test_duplicate_evidence(hypothesis_data, field):
    evidence_id = uuid4()
    hypothesis_data[field] = (evidence_id, evidence_id)

    with pytest.raises(ValidationError):
        Hypothesis(**hypothesis_data)


def test_hypothesis_is_immutable(hypothesis_data):
    hypothesis = Hypothesis(**hypothesis_data)

    with pytest.raises(ValidationError):
        hypothesis.status = HypothesisStatus.CONFIRMED


def test_reject_unknown_fields(hypothesis_data):
    with pytest.raises(ValidationError):
        Hypothesis(**hypothesis_data, unauthorized_field=True)
