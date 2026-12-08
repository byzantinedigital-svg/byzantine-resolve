"""Service layer for evidence-driven investigations."""

from datetime import UTC, datetime
from uuid import UUID

from byzantine_resolve.models.enums import (
    EvidenceSource,
    EvidenceStatus,
    HypothesisStatus,
    InvestigationCategory,
    InvestigationMode,
    InvestigationStatus,
    Severity,
)
from byzantine_resolve.models.evidence import Evidence
from byzantine_resolve.models.hypothesis import Hypothesis
from byzantine_resolve.models.investigation import Investigation


class InvestigationServiceError(Exception):
    """Base exception for investigation service errors."""


class RecordNotFoundError(InvestigationServiceError):
    """Raised when a requested record does not exist."""


class InvestigationRuleError(InvestigationServiceError):
    """Raised when an investigation rule is violated."""


class InvestigationService:
    """Manage investigations, evidence, and hypotheses."""

    def __init__(self):
        self._investigations: dict[UUID, Investigation] = {}
        self._evidence: dict[UUID, Evidence] = {}
        self._hypotheses: dict[UUID, Hypothesis] = {}

    def create_investigation(
        self,
        title: str,
        description: str,
        category: InvestigationCategory,
        mode: InvestigationMode = InvestigationMode.LEARNING,
        severity: Severity = Severity.MEDIUM,
    ) -> Investigation:
        """Create and register a new investigation."""

        investigation = Investigation(
            title=title,
            description=description,
            category=category,
            mode=mode,
            severity=severity,
        )

        self._investigations[investigation.id] = investigation

        return investigation

    def get_investigation(
        self,
        investigation_id: UUID,
    ) -> Investigation:
        """Retrieve an investigation by its unique identifier."""

        if investigation_id not in self._investigations:
            raise RecordNotFoundError("Investigation not found.")

        return self._investigations[investigation_id]

    def list_investigations(self) -> tuple[Investigation, ...]:
        """Return all registered investigations."""

        return tuple(self._investigations.values())

    def _require_active_investigation(
        self,
        investigation_id: UUID,
    ) -> Investigation:
        """Prevent changes to resolved or closed investigations."""

        investigation = self.get_investigation(investigation_id)

        if investigation.status in (
            InvestigationStatus.RESOLVED,
            InvestigationStatus.CLOSED,
        ):
            raise InvestigationRuleError(
                "Resolved or closed investigations cannot be modified."
            )

        return investigation

    def _update_investigation(
        self,
        investigation: Investigation,
        **changes,
    ) -> Investigation:
        """Validate and store an updated investigation."""

        data = investigation.model_dump()
        data.update(changes)
        data["updated_at"] = datetime.now(UTC)

        updated = Investigation.model_validate(data)

        self._investigations[updated.id] = updated

        return updated

    def start_investigation(
        self,
        investigation_id: UUID,
    ) -> Investigation:
        """Transition an open investigation into active investigation."""

        investigation = self._require_active_investigation(
            investigation_id
        )

        if investigation.status != InvestigationStatus.OPEN:
            raise InvestigationRuleError(
                "Only open investigations can be started."
            )

        return self._update_investigation(
            investigation,
            status=InvestigationStatus.IN_PROGRESS,
        )

    def add_evidence(
        self,
        investigation_id: UUID,
        title: str,
        description: str,
        source: EvidenceSource,
        source_reference: str,
    ) -> Evidence:
        """Register new, initially unverified evidence."""

        investigation = self._require_active_investigation(
            investigation_id
        )

        evidence = Evidence(
            investigation_id=investigation.id,
            title=title,
            description=description,
            source=source,
            source_reference=source_reference,
        )

        self._update_investigation(
            investigation,
            evidence_ids=(
                *investigation.evidence_ids,
                evidence.id,
            ),
        )

        self._evidence[evidence.id] = evidence

        return evidence

    def get_evidence(
        self,
        investigation_id: UUID,
        evidence_id: UUID,
    ) -> Evidence:
        """Retrieve evidence belonging to the specified investigation."""

        investigation = self.get_investigation(investigation_id)

        if evidence_id not in investigation.evidence_ids:
            raise RecordNotFoundError(
                "Evidence not found in this investigation."
            )

        evidence = self._evidence.get(evidence_id)

        if evidence is None:
            raise RecordNotFoundError("Evidence not found.")

        if evidence.investigation_id != investigation_id:
            raise InvestigationRuleError(
                "Evidence belongs to a different investigation."
            )

        return evidence

    def list_evidence(
        self,
        investigation_id: UUID,
    ) -> tuple[Evidence, ...]:
        """Return evidence registered to an investigation."""

        investigation = self.get_investigation(investigation_id)

        return tuple(
            self.get_evidence(investigation_id, evidence_id)
            for evidence_id in investigation.evidence_ids
        )

    def verify_evidence(
        self,
        investigation_id: UUID,
        evidence_id: UUID,
        status: EvidenceStatus,
        verified_by: str,
        verification_notes: str,
    ) -> Evidence:
        """Record a documented evidence verification decision."""

        investigation = self._require_active_investigation(
            investigation_id
        )

        evidence = self.get_evidence(
            investigation_id,
            evidence_id,
        )

        if evidence.source == EvidenceSource.AI_GENERATED:
            raise InvestigationRuleError(
                "AI-generated evidence requires independent evidence."
            )

        if evidence.status != EvidenceStatus.UNVERIFIED:
            raise InvestigationRuleError(
                "Evidence has already been reviewed."
            )

        if status not in (
            EvidenceStatus.CONFIRMED,
            EvidenceStatus.CONTRADICTED,
        ):
            raise InvestigationRuleError(
                "Invalid evidence verification status."
            )

        data = evidence.model_dump()

        data.update(
            status=status,
            verified_by=verified_by,
            verification_notes=verification_notes,
            verified_at=datetime.now(UTC),
        )

        updated = Evidence.model_validate(data)

        self._update_investigation(investigation)

        self._evidence[evidence_id] = updated

        return updated

    def add_hypothesis(
        self,
        investigation_id: UUID,
        title: str,
        description: str,
    ) -> Hypothesis:
        """Register a new proposed hypothesis."""

        investigation = self._require_active_investigation(
            investigation_id
        )

        hypothesis = Hypothesis(
            investigation_id=investigation.id,
            title=title,
            description=description,
        )

        self._update_investigation(
            investigation,
            hypothesis_ids=(
                *investigation.hypothesis_ids,
                hypothesis.id,
            ),
        )

        self._hypotheses[hypothesis.id] = hypothesis

        return hypothesis

    def get_hypothesis(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
    ) -> Hypothesis:
        """Retrieve a hypothesis belonging to an investigation."""

        investigation = self.get_investigation(investigation_id)

        if hypothesis_id not in investigation.hypothesis_ids:
            raise RecordNotFoundError(
                "Hypothesis not found in this investigation."
            )

        hypothesis = self._hypotheses.get(hypothesis_id)

        if hypothesis is None:
            raise RecordNotFoundError("Hypothesis not found.")

        if hypothesis.investigation_id != investigation_id:
            raise InvestigationRuleError(
                "Hypothesis belongs to a different investigation."
            )

        return hypothesis

    def list_hypotheses(
        self,
        investigation_id: UUID,
    ) -> tuple[Hypothesis, ...]:
        """Return all hypotheses registered to an investigation."""

        investigation = self.get_investigation(investigation_id)

        return tuple(
            self.get_hypothesis(investigation_id, hypothesis_id)
            for hypothesis_id in investigation.hypothesis_ids
        )

    def _require_unresolved_hypothesis(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
    ) -> Hypothesis:
        """Prevent changes to finalized hypotheses."""

        hypothesis = self.get_hypothesis(
            investigation_id,
            hypothesis_id,
        )

        if hypothesis.status in (
            HypothesisStatus.CONFIRMED,
            HypothesisStatus.ELIMINATED,
        ):
            raise InvestigationRuleError(
                "Finalized hypotheses cannot be modified."
            )

        return hypothesis

    def _require_confirmed_evidence(
        self,
        investigation_id: UUID,
        evidence_id: UUID,
    ) -> Evidence:
        """Require independently reviewed evidence."""

        evidence = self.get_evidence(
            investigation_id,
            evidence_id,
        )

        if evidence.source == EvidenceSource.AI_GENERATED:
            raise InvestigationRuleError(
                "AI-generated evidence cannot establish a conclusion."
            )

        if evidence.status != EvidenceStatus.CONFIRMED:
            raise InvestigationRuleError(
                "Only confirmed evidence may support a conclusion."
            )

        return evidence

    def associate_evidence(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
        evidence_id: UUID,
        supports: bool,
    ) -> Hypothesis:
        """Associate confirmed evidence with a hypothesis."""

        investigation = self._require_active_investigation(
            investigation_id
        )

        hypothesis = self._require_unresolved_hypothesis(
            investigation_id,
            hypothesis_id,
        )

        self._require_confirmed_evidence(
            investigation_id,
            evidence_id,
        )

        if not isinstance(supports, bool):
            raise InvestigationRuleError(
                "Evidence association requires a boolean decision."
            )

        if (
            evidence_id in hypothesis.supporting_evidence_ids
            or evidence_id in hypothesis.contradicting_evidence_ids
        ):
            raise InvestigationRuleError(
                "Evidence is already associated with this hypothesis."
            )

        data = hypothesis.model_dump()

        if supports:
            data["supporting_evidence_ids"] = (
                *hypothesis.supporting_evidence_ids,
                evidence_id,
            )
        else:
            data["contradicting_evidence_ids"] = (
                *hypothesis.contradicting_evidence_ids,
                evidence_id,
            )

        if (
            data["supporting_evidence_ids"]
            and not data["contradicting_evidence_ids"]
        ):
            data["status"] = HypothesisStatus.SUPPORTED
        else:
            data["status"] = HypothesisStatus.UNDER_INVESTIGATION

        updated = Hypothesis.model_validate(data)

        self._update_investigation(investigation)

        self._hypotheses[hypothesis_id] = updated

        return updated

    def resolve_hypothesis(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
        status: HypothesisStatus,
        resolved_by: str,
        resolution_notes: str,
    ) -> Hypothesis:
        """Finalize a hypothesis using confirmed evidence."""

        investigation = self._require_active_investigation(
            investigation_id
        )

        hypothesis = self._require_unresolved_hypothesis(
            investigation_id,
            hypothesis_id,
        )

        if status not in (
            HypothesisStatus.CONFIRMED,
            HypothesisStatus.ELIMINATED,
        ):
            raise InvestigationRuleError(
                "Invalid hypothesis resolution status."
            )

        for evidence_id in (
            *hypothesis.supporting_evidence_ids,
            *hypothesis.contradicting_evidence_ids,
        ):
            self._require_confirmed_evidence(
                investigation_id,
                evidence_id,
            )

        if status == HypothesisStatus.CONFIRMED:
            if not hypothesis.supporting_evidence_ids:
                raise InvestigationRuleError(
                    "Confirmation requires supporting evidence."
                )

        if status == HypothesisStatus.ELIMINATED:
            if not hypothesis.contradicting_evidence_ids:
                raise InvestigationRuleError(
                    "Elimination requires contradicting evidence."
                )

        data = hypothesis.model_dump()

        data.update(
            status=status,
            resolved_by=resolved_by,
            resolution_notes=resolution_notes,
            resolved_at=datetime.now(UTC),
        )

        updated = Hypothesis.model_validate(data)

        self._update_investigation(investigation)

        self._hypotheses[hypothesis_id] = updated

        return updated



    def resolve_investigation(
        self,
        investigation_id: UUID,
        root_cause_hypothesis_id: UUID,
        resolution_summary: str,
        resolved_by: str,
    ) -> Investigation:
        """Resolve an investigation using a confirmed root cause."""

        investigation = self._require_active_investigation(
            investigation_id
        )

        if investigation.status != InvestigationStatus.IN_PROGRESS:
            raise InvestigationRuleError(
                "Only active investigations can be resolved."
            )

        hypothesis = self.get_hypothesis(
            investigation_id,
            root_cause_hypothesis_id,
        )

        if hypothesis.status != HypothesisStatus.CONFIRMED:
            raise InvestigationRuleError(
                "Root cause hypothesis must be confirmed."
            )

        if not hypothesis.supporting_evidence_ids:
            raise InvestigationRuleError(
                "Root cause requires confirmed supporting evidence."
            )

        for evidence_id in (
            *hypothesis.supporting_evidence_ids,
            *hypothesis.contradicting_evidence_ids,
        ):
            self._require_confirmed_evidence(
                investigation_id,
                evidence_id,
            )

        return self._update_investigation(
            investigation,
            status=InvestigationStatus.RESOLVED,
            root_cause_hypothesis_id=hypothesis.id,
            resolution_summary=resolution_summary,
            resolved_by=resolved_by,
            resolved_at=datetime.now(UTC),
        )

    def close_investigation(
        self,
        investigation_id: UUID,
    ) -> Investigation:
        """Close a previously resolved investigation."""

        investigation = self.get_investigation(
            investigation_id
        )

        if investigation.status != InvestigationStatus.RESOLVED:
            raise InvestigationRuleError(
                "Only resolved investigations can be closed."
            )

        return self._update_investigation(
            investigation,
            status=InvestigationStatus.CLOSED,
        )
