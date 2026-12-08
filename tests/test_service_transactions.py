"""Integration tests for atomic investigation transactions."""

import pytest

from byzantine_resolve.models.enums import (
    EvidenceSource,
    EvidenceStatus,
    HypothesisStatus,
    InvestigationCategory,
)
from byzantine_resolve.repositories.investigation_repository import (
    InvestigationRepository,
)
from byzantine_resolve.services.investigation_service import (
    InvestigationService,
)


@pytest.fixture
def service():
    instance = InvestigationService()

    try:
        yield instance
    finally:
        instance.dispose()


@pytest.fixture
def investigation(service):
    return service.create_investigation(
        title="Transaction test",
        description="Verify atomic database operations.",
        category=InvestigationCategory.IT_SUPPORT,
    )


@pytest.fixture
def evidence(service, investigation):
    return service.add_evidence(
        investigation_id=investigation.id,
        title="DNS test output",
        description="DNS lookup failed.",
        source=EvidenceSource.DEMO_SIMULATION,
        source_reference="Simulated command output",
    )


@pytest.fixture
def hypothesis(service, investigation):
    return service.add_hypothesis(
        investigation_id=investigation.id,
        title="DNS failure",
        description="DNS server is unavailable.",
    )


def force_update_failure(self, investigation):
    """Simulate a failure during the parent investigation update."""

    raise RuntimeError("Simulated database update failure.")


def test_evidence_creation_rolls_back(
    service,
    investigation,
    monkeypatch,
):
    before = service.get_investigation(investigation.id)

    monkeypatch.setattr(
        InvestigationRepository,
        "update",
        force_update_failure,
    )

    with pytest.raises(RuntimeError, match="Simulated"):
        service.add_evidence(
            investigation_id=investigation.id,
            title="Temporary evidence",
            description="This record must not survive.",
            source=EvidenceSource.DEMO_SIMULATION,
            source_reference="Rollback test",
        )

    assert service.list_evidence(investigation.id) == ()

    assert service.get_investigation(investigation.id) == before


def test_evidence_verification_rolls_back(
    service,
    investigation,
    evidence,
    monkeypatch,
):
    before = service.get_investigation(investigation.id)

    monkeypatch.setattr(
        InvestigationRepository,
        "update",
        force_update_failure,
    )

    with pytest.raises(RuntimeError, match="Simulated"):
        service.verify_evidence(
            investigation_id=investigation.id,
            evidence_id=evidence.id,
            status=EvidenceStatus.CONFIRMED,
            verified_by="Test analyst",
            verification_notes="Reviewed evidence.",
        )

    restored = service.get_evidence(
        investigation.id,
        evidence.id,
    )

    assert restored == evidence
    assert restored.status == EvidenceStatus.UNVERIFIED
    assert restored.verified_at is None

    assert service.get_investigation(investigation.id) == before


def test_hypothesis_creation_rolls_back(
    service,
    investigation,
    monkeypatch,
):
    before = service.get_investigation(investigation.id)

    monkeypatch.setattr(
        InvestigationRepository,
        "update",
        force_update_failure,
    )

    with pytest.raises(RuntimeError, match="Simulated"):
        service.add_hypothesis(
            investigation_id=investigation.id,
            title="Temporary hypothesis",
            description="This hypothesis must not survive.",
        )

    assert service.list_hypotheses(investigation.id) == ()

    assert service.get_investigation(investigation.id) == before


def test_evidence_association_rolls_back(
    service,
    investigation,
    evidence,
    hypothesis,
    monkeypatch,
):
    service.verify_evidence(
        investigation_id=investigation.id,
        evidence_id=evidence.id,
        status=EvidenceStatus.CONFIRMED,
        verified_by="Test analyst",
        verification_notes="Reviewed evidence.",
    )

    before = service.get_investigation(investigation.id)

    monkeypatch.setattr(
        InvestigationRepository,
        "update",
        force_update_failure,
    )

    with pytest.raises(RuntimeError, match="Simulated"):
        service.associate_evidence(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            evidence_id=evidence.id,
            supports=True,
        )

    restored = service.get_hypothesis(
        investigation.id,
        hypothesis.id,
    )

    assert restored == hypothesis
    assert restored.status == HypothesisStatus.PROPOSED
    assert restored.supporting_evidence_ids == ()

    assert service.get_investigation(investigation.id) == before


def test_hypothesis_resolution_rolls_back(
    service,
    investigation,
    evidence,
    hypothesis,
    monkeypatch,
):
    service.verify_evidence(
        investigation_id=investigation.id,
        evidence_id=evidence.id,
        status=EvidenceStatus.CONFIRMED,
        verified_by="Test analyst",
        verification_notes="Reviewed evidence.",
    )

    supported = service.associate_evidence(
        investigation_id=investigation.id,
        hypothesis_id=hypothesis.id,
        evidence_id=evidence.id,
        supports=True,
    )

    before = service.get_investigation(investigation.id)

    monkeypatch.setattr(
        InvestigationRepository,
        "update",
        force_update_failure,
    )

    with pytest.raises(RuntimeError, match="Simulated"):
        service.resolve_hypothesis(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            status=HypothesisStatus.CONFIRMED,
            resolved_by="Test analyst",
            resolution_notes="Evidence supports diagnosis.",
        )

    restored = service.get_hypothesis(
        investigation.id,
        hypothesis.id,
    )

    assert restored == supported
    assert restored.status == HypothesisStatus.SUPPORTED
    assert restored.resolved_at is None

    assert service.get_investigation(investigation.id) == before
