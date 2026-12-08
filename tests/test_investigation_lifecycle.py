"""End-to-end tests for the investigation lifecycle."""

import pytest
from pydantic import ValidationError

from byzantine_resolve.models.enums import (
    EvidenceSource,
    EvidenceStatus,
    HypothesisStatus,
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
        title="DNS connectivity failure",
        description="Workstation cannot resolve domain names.",
        category=InvestigationCategory.IT_SUPPORT,
    )


@pytest.fixture
def active_investigation(service, investigation):
    return service.start_investigation(investigation.id)


@pytest.fixture
def confirmed_root_cause(service, active_investigation):
    investigation_id = active_investigation.id

    evidence = service.add_evidence(
        investigation_id=investigation_id,
        title="Incorrect DNS configuration",
        description="Configured DNS server address is incorrect.",
        source=EvidenceSource.COMMAND_OUTPUT,
        source_reference="Manual ipconfig and DNS tests",
    )

    service.verify_evidence(
        investigation_id=investigation_id,
        evidence_id=evidence.id,
        status=EvidenceStatus.CONFIRMED,
        verified_by="Human investigator",
        verification_notes="Compared configuration with approved settings.",
    )

    hypothesis = service.add_hypothesis(
        investigation_id=investigation_id,
        title="Incorrect DNS configuration",
        description="Incorrect DNS settings prevent name resolution.",
    )

    service.associate_evidence(
        investigation_id,
        hypothesis.id,
        evidence.id,
        True,
    )

    return service.resolve_hypothesis(
        investigation_id=investigation_id,
        hypothesis_id=hypothesis.id,
        status=HypothesisStatus.CONFIRMED,
        resolved_by="Human investigator",
        resolution_notes="Diagnostic results support this root cause.",
    )


@pytest.fixture
def resolved_investigation(
    service, active_investigation, confirmed_root_cause
):
    return service.resolve_investigation(
        investigation_id=active_investigation.id,
        root_cause_hypothesis_id=confirmed_root_cause.id,
        resolution_summary="Corrected DNS configuration.",
        resolved_by="Human investigator",
    )


def test_complete_investigation_lifecycle(
    service, resolved_investigation, confirmed_root_cause
):
    assert resolved_investigation.status == InvestigationStatus.RESOLVED

    assert (
        resolved_investigation.root_cause_hypothesis_id
        == confirmed_root_cause.id
    )

    closed = service.close_investigation(
        resolved_investigation.id
    )

    assert closed.status == InvestigationStatus.CLOSED
    assert closed.resolution_summary == "Corrected DNS configuration."
    assert closed.resolved_at is not None
    assert closed.updated_at >= closed.resolved_at


def test_reject_closing_open_investigation(service, investigation):
    with pytest.raises(InvestigationRuleError):
        service.close_investigation(investigation.id)


def test_reject_closing_active_investigation(
    service, active_investigation
):
    with pytest.raises(InvestigationRuleError):
        service.close_investigation(active_investigation.id)


def test_reject_unconfirmed_root_cause(
    service, active_investigation
):
    hypothesis = service.add_hypothesis(
        investigation_id=active_investigation.id,
        title="Possible DNS failure",
        description="DNS server may be unavailable.",
    )

    with pytest.raises(InvestigationRuleError):
        service.resolve_investigation(
            investigation_id=active_investigation.id,
            root_cause_hypothesis_id=hypothesis.id,
            resolution_summary="Unsupported conclusion.",
            resolved_by="Human investigator",
        )


def test_reject_cross_investigation_root_cause(
    service, confirmed_root_cause
):
    other = service.create_investigation(
        title="Separate case",
        description="Unrelated connectivity issue.",
        category=InvestigationCategory.IT_SUPPORT,
    )

    service.start_investigation(other.id)

    with pytest.raises(RecordNotFoundError):
        service.resolve_investigation(
            investigation_id=other.id,
            root_cause_hypothesis_id=confirmed_root_cause.id,
            resolution_summary="Incorrect evidence association.",
            resolved_by="Human investigator",
        )


@pytest.mark.parametrize(
    "summary, investigator",
    [
        ("", "Human investigator"),
        ("   ", "Human investigator"),
        ("Corrected DNS configuration.", ""),
        ("Corrected DNS configuration.", "   "),
    ],
)
def test_reject_missing_resolution_documentation(
    service, active_investigation, confirmed_root_cause,
    summary, investigator
):
    with pytest.raises(ValidationError):
        service.resolve_investigation(
            investigation_id=active_investigation.id,
            root_cause_hypothesis_id=confirmed_root_cause.id,
            resolution_summary=summary,
            resolved_by=investigator,
        )

    unchanged = service.get_investigation(
        active_investigation.id
    )

    assert unchanged.status == InvestigationStatus.IN_PROGRESS
    assert unchanged.resolved_at is None


@pytest.mark.parametrize("close_first", [True, False])
def test_reject_finalized_investigation_evidence(
    service, resolved_investigation, close_first
):
    investigation_id = resolved_investigation.id

    if close_first:
        service.close_investigation(investigation_id)

    with pytest.raises(InvestigationRuleError):
        service.add_evidence(
            investigation_id=investigation_id,
            title="New evidence",
            description="Attempted modification of finalized case.",
            source=EvidenceSource.USER_REPORTED,
            source_reference="Manual report",
        )


@pytest.mark.parametrize("close_first", [True, False])
def test_reject_finalized_investigation_hypotheses(
    service, resolved_investigation, close_first
):
    investigation_id = resolved_investigation.id

    if close_first:
        service.close_investigation(investigation_id)

    with pytest.raises(InvestigationRuleError):
        service.add_hypothesis(
            investigation_id=investigation_id,
            title="New hypothesis",
            description="Attempted modification of finalized case.",
        )


def test_reject_reopening_closed_investigation(
    service, resolved_investigation
):
    investigation_id = resolved_investigation.id

    service.close_investigation(investigation_id)

    with pytest.raises(InvestigationRuleError):
        service.start_investigation(investigation_id)


def test_reject_closing_twice(service, resolved_investigation):
    investigation_id = resolved_investigation.id

    service.close_investigation(investigation_id)

    with pytest.raises(InvestigationRuleError):
        service.close_investigation(investigation_id)


def test_closed_investigation_remains_readable(
    service, resolved_investigation
):
    investigation_id = resolved_investigation.id

    service.close_investigation(investigation_id)

    assert len(service.list_evidence(investigation_id)) == 1
    assert len(service.list_hypotheses(investigation_id)) == 1

    assert (
        service.get_investigation(investigation_id).status
        == InvestigationStatus.CLOSED
    )


def test_conflicting_evidence_requires_review(
    service, active_investigation
):
    investigation_id = active_investigation.id

    hypothesis = service.add_hypothesis(
        investigation_id=investigation_id,
        title="DNS server failure",
        description="DNS server may be unavailable.",
    )

    for supports in (True, False):
        evidence = service.add_evidence(
            investigation_id=investigation_id,
            title=f"Diagnostic result: {supports}",
            description="Recorded diagnostic observation.",
            source=EvidenceSource.COMMAND_OUTPUT,
            source_reference="Manual diagnostic test",
        )

        service.verify_evidence(
            investigation_id=investigation_id,
            evidence_id=evidence.id,
            status=EvidenceStatus.CONFIRMED,
            verified_by="Human investigator",
            verification_notes="Reviewed diagnostic observation.",
        )

        service.associate_evidence(
            investigation_id,
            hypothesis.id,
            evidence.id,
            supports,
        )

    updated = service.get_hypothesis(
        investigation_id, hypothesis.id
    )

    assert updated.status == HypothesisStatus.UNDER_INVESTIGATION
    assert len(updated.supporting_evidence_ids) == 1
    assert len(updated.contradicting_evidence_ids) == 1
