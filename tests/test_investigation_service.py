"""Automated tests for the investigation service."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from byzantine_resolve.models.enums import (
    EvidenceSource,
    EvidenceStatus,
    InvestigationCategory,
    InvestigationStatus,
)
from byzantine_resolve.services.investigation_service import (
    InvestigationRuleError,
    InvestigationService,
    RecordNotFoundError,
)


@pytest.fixture
def service():
    return InvestigationService()


@pytest.fixture
def investigation(service):
    return service.create_investigation(
        title="DNS troubleshooting",
        description="Workstation cannot resolve domain names.",
        category=InvestigationCategory.IT_SUPPORT,
    )


@pytest.fixture
def evidence(service, investigation):
    return service.add_evidence(
        investigation_id=investigation.id,
        title="DNS timeout",
        description="DNS lookup returned a timeout.",
        source=EvidenceSource.COMMAND_OUTPUT,
        source_reference="Manual nslookup test",
    )


def test_create_investigation(service, investigation):
    assert investigation.status == InvestigationStatus.OPEN
    assert service.get_investigation(investigation.id) == investigation


def test_list_investigations(service, investigation):
    assert service.list_investigations() == (investigation,)


def test_missing_investigation(service):
    with pytest.raises(RecordNotFoundError):
        service.get_investigation(uuid4())


def test_start_investigation(service, investigation):
    updated = service.start_investigation(investigation.id)

    assert updated.status == InvestigationStatus.IN_PROGRESS
    assert service.get_investigation(investigation.id) == updated


def test_cannot_start_twice(service, investigation):
    service.start_investigation(investigation.id)

    with pytest.raises(InvestigationRuleError):
        service.start_investigation(investigation.id)


def test_register_evidence(service, investigation, evidence):
    updated = service.get_investigation(investigation.id)

    assert evidence.status == EvidenceStatus.UNVERIFIED
    assert evidence.id in updated.evidence_ids
    assert evidence.investigation_id == investigation.id


def test_retrieve_evidence(service, investigation, evidence):
    retrieved = service.get_evidence(
        investigation.id,
        evidence.id,
    )

    assert retrieved == evidence


def test_list_evidence(service, investigation, evidence):
    assert service.list_evidence(investigation.id) == (evidence,)


def test_missing_evidence(service, investigation):
    with pytest.raises(RecordNotFoundError):
        service.get_evidence(investigation.id, uuid4())


def test_reject_cross_investigation_evidence(
    service, investigation, evidence
):
    other = service.create_investigation(
        title="Separate investigation",
        description="Unrelated workstation issue.",
        category=InvestigationCategory.IT_SUPPORT,
    )

    with pytest.raises(RecordNotFoundError):
        service.get_evidence(other.id, evidence.id)


@pytest.mark.parametrize(
    "status",
    [EvidenceStatus.CONFIRMED, EvidenceStatus.CONTRADICTED],
)
def test_verify_evidence(service, investigation, evidence, status):
    updated = service.verify_evidence(
        investigation_id=investigation.id,
        evidence_id=evidence.id,
        status=status,
        verified_by="Human investigator",
        verification_notes="Reviewed original diagnostic output.",
    )

    assert updated.status == status
    assert updated.verified_by == "Human investigator"
    assert updated.verified_at is not None
    assert service.get_evidence(
        investigation.id, evidence.id
    ) == updated


def test_reject_ai_evidence_verification(service, investigation):
    evidence = service.add_evidence(
        investigation_id=investigation.id,
        title="AI suggestion",
        description="AI suspects a DNS configuration issue.",
        source=EvidenceSource.AI_GENERATED,
        source_reference="Demo AI assistant",
    )

    with pytest.raises(InvestigationRuleError):
        service.verify_evidence(
            investigation_id=investigation.id,
            evidence_id=evidence.id,
            status=EvidenceStatus.CONFIRMED,
            verified_by="AI assistant",
            verification_notes="AI claims this is correct.",
        )


def test_reject_reverification(service, investigation, evidence):
    service.verify_evidence(
        investigation_id=investigation.id,
        evidence_id=evidence.id,
        status=EvidenceStatus.CONFIRMED,
        verified_by="Human investigator",
        verification_notes="Reviewed diagnostic output.",
    )

    with pytest.raises(InvestigationRuleError):
        service.verify_evidence(
            investigation_id=investigation.id,
            evidence_id=evidence.id,
            status=EvidenceStatus.CONTRADICTED,
            verified_by="Another investigator",
            verification_notes="Attempted overwrite.",
        )


def test_reject_invalid_verification_status(
    service, investigation, evidence
):
    with pytest.raises(InvestigationRuleError):
        service.verify_evidence(
            investigation_id=investigation.id,
            evidence_id=evidence.id,
            status=EvidenceStatus.UNVERIFIED,
            verified_by="Human investigator",
            verification_notes="Invalid status transition.",
        )


@pytest.mark.parametrize(
    "verified_by, notes",
    [
        ("", "Reviewed evidence."),
        ("Human investigator", ""),
        ("   ", "Reviewed evidence."),
        ("Human investigator", "   "),
    ],
)
def test_reject_missing_verification_details(
    service, investigation, evidence, verified_by, notes
):
    with pytest.raises(ValidationError):
        service.verify_evidence(
            investigation_id=investigation.id,
            evidence_id=evidence.id,
            status=EvidenceStatus.CONFIRMED,
            verified_by=verified_by,
            verification_notes=notes,
        )

    unchanged = service.get_evidence(
        investigation.id,
        evidence.id,
    )

    assert unchanged.status == EvidenceStatus.UNVERIFIED
