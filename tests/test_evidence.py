"""Automated tests for evidence integrity and verification."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from byzantine_resolve.models.enums import EvidenceSource, EvidenceStatus
from byzantine_resolve.models.evidence import Evidence


@pytest.fixture
def evidence_data():
    """Provide reusable sample evidence."""
    return {
        "investigation_id": uuid4(),
        "title": "DNS resolution failure",
        "description": "DNS lookup returned a timeout.",
        "source": EvidenceSource.COMMAND_OUTPUT,
        "source_reference": "Manual diagnostic output",
    }


def test_evidence_defaults(evidence_data):
    evidence = Evidence(**evidence_data)

    assert evidence.status == EvidenceStatus.UNVERIFIED
    assert evidence.id is not None
    assert evidence.created_at is not None
    assert evidence.verified_by is None


def test_unique_evidence_ids(evidence_data):
    first = Evidence(**evidence_data)
    second = Evidence(**evidence_data)

    assert first.id != second.id


@pytest.mark.parametrize(
    "status",
    [EvidenceStatus.CONFIRMED, EvidenceStatus.CONTRADICTED],
)
def test_valid_human_verification(evidence_data, status):
    evidence = Evidence(
        **evidence_data,
        status=status,
        verified_by="Human investigator",
        verification_notes="Reviewed independent diagnostic output.",
        verified_at=datetime.now(UTC),
    )

    assert evidence.status == status


@pytest.mark.parametrize(
    "status",
    [EvidenceStatus.CONFIRMED, EvidenceStatus.CONTRADICTED],
)
def test_ai_cannot_verify_its_own_evidence(evidence_data, status):
    evidence_data["source"] = EvidenceSource.AI_GENERATED

    with pytest.raises(ValidationError):
        Evidence(
            **evidence_data,
            status=status,
            verified_by="AI assistant",
            verification_notes="AI claims verification.",
            verified_at=datetime.now(UTC),
        )


@pytest.mark.parametrize(
    "missing_field",
    ["verified_by", "verification_notes", "verified_at"],
)
def test_missing_verification_details(evidence_data, missing_field):
    evidence_data.update(
        status=EvidenceStatus.CONFIRMED,
        verified_by="Human investigator",
        verification_notes="Reviewed diagnostic results.",
        verified_at=datetime.now(UTC),
    )

    evidence_data.pop(missing_field)

    with pytest.raises(ValidationError):
        Evidence(**evidence_data)


def test_evidence_is_immutable(evidence_data):
    evidence = Evidence(**evidence_data)

    with pytest.raises(ValidationError):
        evidence.status = EvidenceStatus.CONFIRMED


@pytest.mark.parametrize(
    "field",
    ["title", "description", "source_reference"],
)
def test_reject_empty_evidence_fields(evidence_data, field):
    evidence_data[field] = ""

    with pytest.raises(ValidationError):
        Evidence(**evidence_data)


def test_reject_unknown_fields(evidence_data):
    with pytest.raises(ValidationError):
        Evidence(**evidence_data, unauthorized_field=True)
