"""Service-level tests for evidence-driven hypothesis decisions."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from byzantine_resolve.models.enums import (
    EvidenceSource,
    EvidenceStatus,
    HypothesisStatus,
    InvestigationCategory,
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
def hypothesis(service, investigation):
    return service.add_hypothesis(
        investigation_id=investigation.id,
        title="DNS server failure",
        description="The configured DNS server may be unavailable.",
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


@pytest.fixture
def confirmed_evidence(service, investigation, evidence):
    return service.verify_evidence(
        investigation_id=investigation.id,
        evidence_id=evidence.id,
        status=EvidenceStatus.CONFIRMED,
        verified_by="Human investigator",
        verification_notes="Reviewed original diagnostic output.",
    )


def test_register_hypothesis(service, investigation, hypothesis):
    updated = service.get_investigation(investigation.id)

    assert hypothesis.status == HypothesisStatus.PROPOSED
    assert hypothesis.id in updated.hypothesis_ids
    assert hypothesis.investigation_id == investigation.id


def test_retrieve_hypothesis(service, investigation, hypothesis):
    assert service.get_hypothesis(
        investigation.id, hypothesis.id
    ) == hypothesis


def test_list_hypotheses(service, investigation, hypothesis):
    assert service.list_hypotheses(
        investigation.id
    ) == (hypothesis,)


def test_missing_hypothesis(service, investigation):
    with pytest.raises(RecordNotFoundError):
        service.get_hypothesis(investigation.id, uuid4())


def test_reject_cross_investigation_hypothesis(
    service, hypothesis
):
    other = service.create_investigation(
        title="Separate case",
        description="Unrelated network issue.",
        category=InvestigationCategory.IT_SUPPORT,
    )

    with pytest.raises(RecordNotFoundError):
        service.get_hypothesis(other.id, hypothesis.id)


def test_support_hypothesis(
    service, investigation, hypothesis, confirmed_evidence
):
    updated = service.associate_evidence(
        investigation_id=investigation.id,
        hypothesis_id=hypothesis.id,
        evidence_id=confirmed_evidence.id,
        supports=True,
    )

    assert updated.status == HypothesisStatus.SUPPORTED
    assert confirmed_evidence.id in updated.supporting_evidence_ids


def test_contradict_hypothesis(
    service, investigation, hypothesis, confirmed_evidence
):
    updated = service.associate_evidence(
        investigation_id=investigation.id,
        hypothesis_id=hypothesis.id,
        evidence_id=confirmed_evidence.id,
        supports=False,
    )

    assert updated.status == HypothesisStatus.UNDER_INVESTIGATION
    assert confirmed_evidence.id in updated.contradicting_evidence_ids


def test_reject_unverified_evidence(
    service, investigation, hypothesis, evidence
):
    with pytest.raises(InvestigationRuleError):
        service.associate_evidence(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            evidence_id=evidence.id,
            supports=True,
        )

    assert service.get_hypothesis(
        investigation.id, hypothesis.id
    ) == hypothesis


def test_reject_contradicted_evidence(
    service, investigation, hypothesis, evidence
):
    service.verify_evidence(
        investigation_id=investigation.id,
        evidence_id=evidence.id,
        status=EvidenceStatus.CONTRADICTED,
        verified_by="Human investigator",
        verification_notes="Original claim was incorrect.",
    )

    with pytest.raises(InvestigationRuleError):
        service.associate_evidence(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            evidence_id=evidence.id,
            supports=True,
        )


def test_reject_ai_generated_evidence(
    service, investigation, hypothesis
):
    evidence = service.add_evidence(
        investigation_id=investigation.id,
        title="AI suggestion",
        description="AI suspects DNS server failure.",
        source=EvidenceSource.AI_GENERATED,
        source_reference="Demo AI assistant",
    )

    with pytest.raises(InvestigationRuleError):
        service.associate_evidence(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            evidence_id=evidence.id,
            supports=True,
        )


def test_reject_cross_investigation_association(
    service, confirmed_evidence
):
    other = service.create_investigation(
        title="Separate case",
        description="Unrelated workstation issue.",
        category=InvestigationCategory.IT_SUPPORT,
    )

    hypothesis = service.add_hypothesis(
        investigation_id=other.id,
        title="Network failure",
        description="Possible connectivity issue.",
    )

    with pytest.raises(RecordNotFoundError):
        service.associate_evidence(
            investigation_id=other.id,
            hypothesis_id=hypothesis.id,
            evidence_id=confirmed_evidence.id,
            supports=True,
        )


@pytest.mark.parametrize("supports", [True, False])
def test_reject_duplicate_association(
    service, investigation, hypothesis, confirmed_evidence, supports
):
    service.associate_evidence(
        investigation.id,
        hypothesis.id,
        confirmed_evidence.id,
        True,
    )

    with pytest.raises(InvestigationRuleError):
        service.associate_evidence(
            investigation.id,
            hypothesis.id,
            confirmed_evidence.id,
            supports,
        )


@pytest.mark.parametrize(
    "status",
    [HypothesisStatus.CONFIRMED, HypothesisStatus.ELIMINATED],
)
def test_reject_resolution_without_evidence(
    service, investigation, hypothesis, status
):
    with pytest.raises(InvestigationRuleError):
        service.resolve_hypothesis(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            status=status,
            resolved_by="Human investigator",
            resolution_notes="Unsupported conclusion.",
        )


@pytest.mark.parametrize(
    "supports, status",
    [
        (True, HypothesisStatus.CONFIRMED),
        (False, HypothesisStatus.ELIMINATED),
    ],
)
def test_valid_hypothesis_resolution(
    service, investigation, hypothesis, confirmed_evidence,
    supports, status
):
    service.associate_evidence(
        investigation.id,
        hypothesis.id,
        confirmed_evidence.id,
        supports,
    )

    updated = service.resolve_hypothesis(
        investigation_id=investigation.id,
        hypothesis_id=hypothesis.id,
        status=status,
        resolved_by="Human investigator",
        resolution_notes="Reviewed confirmed evidence.",
    )

    assert updated.status == status
    assert updated.resolved_at is not None
    assert updated.resolved_by == "Human investigator"


def test_reject_invalid_resolution_status(
    service, investigation, hypothesis
):
    with pytest.raises(InvestigationRuleError):
        service.resolve_hypothesis(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            status=HypothesisStatus.PROPOSED,
            resolved_by="Human investigator",
            resolution_notes="Invalid transition.",
        )


def test_reject_blank_resolution_notes(
    service, investigation, hypothesis, confirmed_evidence
):
    service.associate_evidence(
        investigation.id,
        hypothesis.id,
        confirmed_evidence.id,
        True,
    )

    with pytest.raises(ValidationError):
        service.resolve_hypothesis(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            status=HypothesisStatus.CONFIRMED,
            resolved_by="Human investigator",
            resolution_notes="   ",
        )

    assert service.get_hypothesis(
        investigation.id, hypothesis.id
    ).status == HypothesisStatus.SUPPORTED


def test_reject_finalized_hypothesis_changes(
    service, investigation, hypothesis, confirmed_evidence
):
    service.associate_evidence(
        investigation.id,
        hypothesis.id,
        confirmed_evidence.id,
        True,
    )

    service.resolve_hypothesis(
        investigation_id=investigation.id,
        hypothesis_id=hypothesis.id,
        status=HypothesisStatus.CONFIRMED,
        resolved_by="Human investigator",
        resolution_notes="Reviewed confirmed evidence.",
    )

    with pytest.raises(InvestigationRuleError):
        service.resolve_hypothesis(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            status=HypothesisStatus.ELIMINATED,
            resolved_by="Another investigator",
            resolution_notes="Attempted overwrite.",
        )


def test_reject_non_boolean_association(
    service, investigation, hypothesis, confirmed_evidence
):
    with pytest.raises(InvestigationRuleError):
        service.associate_evidence(
            investigation.id,
            hypothesis.id,
            confirmed_evidence.id,
            "yes",
        )
