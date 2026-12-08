"""Automated tests for investigation integrity."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from byzantine_resolve.models.enums import (
    InvestigationCategory,
    InvestigationMode,
    InvestigationStatus,
    Severity,
)
from byzantine_resolve.models.investigation import Investigation


@pytest.fixture
def investigation_data():
    return {
        "title": "Workstation connectivity failure",
        "description": "User cannot access external websites.",
        "category": InvestigationCategory.IT_SUPPORT,
    }


@pytest.fixture
def resolved_data(investigation_data):
    hypothesis_id = uuid4()
    now = datetime.now(UTC)

    return {
        **investigation_data,
        "status": InvestigationStatus.RESOLVED,
        "evidence_ids": (uuid4(),),
        "hypothesis_ids": (hypothesis_id,),
        "root_cause_hypothesis_id": hypothesis_id,
        "resolution_summary": "Corrected DNS configuration.",
        "resolved_by": "Human investigator",
        "created_at": now - timedelta(minutes=10),
        "updated_at": now,
        "resolved_at": now,
    }


def test_investigation_defaults(investigation_data):
    investigation = Investigation(**investigation_data)

    assert investigation.status == InvestigationStatus.OPEN
    assert investigation.mode == InvestigationMode.LEARNING
    assert investigation.severity == Severity.MEDIUM
    assert investigation.evidence_ids == ()
    assert investigation.hypothesis_ids == ()


def test_unique_investigation_ids(investigation_data):
    first = Investigation(**investigation_data)
    second = Investigation(**investigation_data)

    assert first.id != second.id


def test_professional_security_investigation(investigation_data):
    investigation_data.update(
        category=InvestigationCategory.CYBERSECURITY,
        mode=InvestigationMode.PROFESSIONAL,
        severity=Severity.CRITICAL,
    )

    investigation = Investigation(**investigation_data)

    assert investigation.category == InvestigationCategory.CYBERSECURITY
    assert investigation.mode == InvestigationMode.PROFESSIONAL
    assert investigation.severity == Severity.CRITICAL


@pytest.mark.parametrize(
    "field",
    ["evidence_ids", "hypothesis_ids"],
)
def test_duplicate_references(investigation_data, field):
    reference_id = uuid4()
    investigation_data[field] = (reference_id, reference_id)

    with pytest.raises(ValidationError):
        Investigation(**investigation_data)


def test_invalid_root_cause_reference(investigation_data):
    with pytest.raises(ValidationError):
        Investigation(
            **investigation_data,
            hypothesis_ids=(uuid4(),),
            root_cause_hypothesis_id=uuid4(),
        )


@pytest.mark.parametrize(
    "status",
    [InvestigationStatus.RESOLVED, InvestigationStatus.CLOSED],
)
def test_valid_resolution(resolved_data, status):
    resolved_data["status"] = status

    investigation = Investigation(**resolved_data)

    assert investigation.status == status


@pytest.mark.parametrize(
    "field",
    [
        "evidence_ids",
        "root_cause_hypothesis_id",
        "resolution_summary",
        "resolved_by",
        "resolved_at",
    ],
)
def test_missing_resolution_requirements(resolved_data, field):
    resolved_data.pop(field)

    with pytest.raises(ValidationError):
        Investigation(**resolved_data)


def test_update_before_creation(investigation_data):
    now = datetime.now(UTC)

    with pytest.raises(ValidationError):
        Investigation(
            **investigation_data,
            created_at=now,
            updated_at=now - timedelta(minutes=1),
        )


def test_resolution_before_creation(resolved_data):
    resolved_data["resolved_at"] = (
        resolved_data["created_at"] - timedelta(minutes=1)
    )

    with pytest.raises(ValidationError):
        Investigation(**resolved_data)


def test_resolution_after_update(resolved_data):
    resolved_data["resolved_at"] = (
        resolved_data["updated_at"] + timedelta(minutes=1)
    )

    with pytest.raises(ValidationError):
        Investigation(**resolved_data)


def test_investigation_is_immutable(investigation_data):
    investigation = Investigation(**investigation_data)

    with pytest.raises(ValidationError):
        investigation.status = InvestigationStatus.RESOLVED


def test_reject_unknown_fields(investigation_data):
    with pytest.raises(ValidationError):
        Investigation(**investigation_data, unauthorized_field=True)
