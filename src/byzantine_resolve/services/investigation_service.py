"""Database-backed investigation service."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session, sessionmaker

from byzantine_resolve.db.base import Base
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.models.enums import (
    EvidenceSource,
    EvidenceStatus,
    HypothesisStatus,
    InvestigationCategory,
    InvestigationMode,
    InvestigationStatus,
    InvestigationType,
    Severity,
)
from byzantine_resolve.models.evidence import Evidence
from byzantine_resolve.models.hypothesis import Hypothesis
from byzantine_resolve.models.investigation import Investigation
from byzantine_resolve.services.unit_of_work import (
    InvestigationUnitOfWork,
    investigation_unit_of_work,
)


class InvestigationServiceError(Exception):
    """Base exception for investigation service errors."""


class RecordNotFoundError(InvestigationServiceError):
    """Raised when a requested record does not exist."""


class InvestigationRuleError(InvestigationServiceError):
    """Raised when an investigation rule is violated."""


class InvestigationService:
    """Manage investigations using persistent repositories."""

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        self._owned_engine = None

        if session_factory is None:
            self._owned_engine = create_database_engine("sqlite:///:memory:")
            Base.metadata.create_all(self._owned_engine)
            session_factory = create_session_factory(self._owned_engine)

        self._session_factory = session_factory

    def dispose(self) -> None:
        """Release database resources owned by this service."""

        if self._owned_engine is not None:
            self._owned_engine.dispose()

    def create_investigation(
        self,
        title: str,
        description: str,
        category: InvestigationCategory,
        mode: InvestigationMode = InvestigationMode.LEARNING,
        severity: Severity = Severity.MEDIUM,
    ) -> Investigation:
        """Create and persist a new investigation."""

        investigation = Investigation(
            title=title,
            description=description,
            category=category,
            investigation_type=InvestigationType.CUSTOM,
            mode=mode,
            severity=severity,
        )
        with investigation_unit_of_work(self._session_factory) as work:
            return work.investigations.add(investigation)

    def get_investigation(
        self,
        investigation_id: UUID,
    ) -> Investigation:
        """Retrieve a persisted investigation."""

        with investigation_unit_of_work(self._session_factory) as work:
            return self._get_investigation(
                work,
                investigation_id,
            )

    def list_investigations(self) -> tuple[Investigation, ...]:
        """Return all persisted investigations."""

        with investigation_unit_of_work(self._session_factory) as work:
            return work.investigations.list_all()

    def _get_investigation(
        self,
        work: InvestigationUnitOfWork,
        investigation_id: UUID,
    ) -> Investigation:
        investigation = work.investigations.get(investigation_id)

        if investigation is None:
            raise RecordNotFoundError("Investigation not found.")

        return investigation

    def _require_active_investigation(
        self,
        work: InvestigationUnitOfWork,
        investigation_id: UUID,
    ) -> Investigation:
        investigation = self._get_investigation(
            work,
            investigation_id,
        )

        if investigation.status in (
            InvestigationStatus.RESOLVED,
            InvestigationStatus.CLOSED,
        ):
            raise InvestigationRuleError("Resolved or closed investigations cannot be modified.")

        return investigation

    def _update_investigation(
        self,
        work: InvestigationUnitOfWork,
        investigation: Investigation,
        **changes,
    ) -> Investigation:
        data = investigation.model_dump()
        data.update(changes)
        data["updated_at"] = datetime.now(UTC)

        updated = Investigation.model_validate(data)

        return work.investigations.update(updated)

    def start_investigation(
        self,
        investigation_id: UUID,
    ) -> Investigation:
        """Transition an open investigation into active investigation."""

        with investigation_unit_of_work(self._session_factory) as work:
            investigation = self._require_active_investigation(
                work,
                investigation_id,
            )

            if investigation.status != InvestigationStatus.OPEN:
                raise InvestigationRuleError("Only open investigations can be started.")

            return self._update_investigation(
                work,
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
        """Register and persist unverified evidence."""

        with investigation_unit_of_work(self._session_factory) as work:
            self._require_active_investigation(
                work,
                investigation_id,
            )

            evidence = Evidence(
                investigation_id=investigation_id,
                title=title,
                description=description,
                source=source,
                source_reference=source_reference,
            )

            stored = work.evidence.add(evidence)

            investigation = self._get_investigation(
                work,
                investigation_id,
            )

            self._update_investigation(
                work,
                investigation,
            )

            return stored

    def _get_evidence(
        self,
        work: InvestigationUnitOfWork,
        investigation_id: UUID,
        evidence_id: UUID,
    ) -> Evidence:
        """Retrieve evidence within the correct investigation."""

        self._get_investigation(work, investigation_id)

        evidence = work.evidence.get(
            investigation_id,
            evidence_id,
        )

        if evidence is None:
            raise RecordNotFoundError("Evidence not found in this investigation.")

        return evidence

    def get_evidence(
        self,
        investigation_id: UUID,
        evidence_id: UUID,
    ) -> Evidence:
        """Retrieve persisted evidence."""

        with investigation_unit_of_work(self._session_factory) as work:
            return self._get_evidence(
                work,
                investigation_id,
                evidence_id,
            )

    def list_evidence(
        self,
        investigation_id: UUID,
    ) -> tuple[Evidence, ...]:
        """Return all evidence belonging to an investigation."""

        with investigation_unit_of_work(self._session_factory) as work:
            self._get_investigation(
                work,
                investigation_id,
            )

            return work.evidence.list_for_investigation(investigation_id)

    def verify_evidence(
        self,
        investigation_id: UUID,
        evidence_id: UUID,
        status: EvidenceStatus,
        verified_by: str,
        verification_notes: str,
    ) -> Evidence:
        """Persist a documented evidence verification decision."""

        with investigation_unit_of_work(self._session_factory) as work:
            investigation = self._require_active_investigation(
                work,
                investigation_id,
            )

            evidence = self._get_evidence(
                work,
                investigation_id,
                evidence_id,
            )

            if evidence.source == EvidenceSource.AI_GENERATED:
                raise InvestigationRuleError("AI-generated evidence requires independent evidence.")

            if evidence.status != EvidenceStatus.UNVERIFIED:
                raise InvestigationRuleError("Evidence has already been reviewed.")

            if status not in (
                EvidenceStatus.CONFIRMED,
                EvidenceStatus.CONTRADICTED,
            ):
                raise InvestigationRuleError("Invalid evidence verification status.")

            data = evidence.model_dump()

            data.update(
                status=status,
                verified_by=verified_by,
                verification_notes=verification_notes,
                verified_at=datetime.now(UTC),
            )

            Evidence.model_validate(data)

            verified = work.evidence.verify(
                investigation_id,
                evidence_id,
                status,
                verified_by,
                verification_notes,
            )

            self._update_investigation(
                work,
                investigation,
            )

            return verified

    def add_hypothesis(
        self,
        investigation_id: UUID,
        title: str,
        description: str,
    ) -> Hypothesis:
        """Register and persist a proposed hypothesis."""

        with investigation_unit_of_work(self._session_factory) as work:
            self._require_active_investigation(
                work,
                investigation_id,
            )

            hypothesis = Hypothesis(
                investigation_id=investigation_id,
                title=title,
                description=description,
            )

            stored = work.hypotheses.add(hypothesis)

            investigation = self._get_investigation(
                work,
                investigation_id,
            )

            self._update_investigation(
                work,
                investigation,
            )

            return stored

    def _get_hypothesis(
        self,
        work: InvestigationUnitOfWork,
        investigation_id: UUID,
        hypothesis_id: UUID,
    ) -> Hypothesis:
        """Retrieve a hypothesis within the correct investigation."""

        self._get_investigation(
            work,
            investigation_id,
        )

        hypothesis = work.hypotheses.get(
            investigation_id,
            hypothesis_id,
        )

        if hypothesis is None:
            raise RecordNotFoundError("Hypothesis not found in this investigation.")

        return hypothesis

    def get_hypothesis(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
    ) -> Hypothesis:
        """Retrieve a persisted hypothesis."""

        with investigation_unit_of_work(self._session_factory) as work:
            return self._get_hypothesis(
                work,
                investigation_id,
                hypothesis_id,
            )

    def list_hypotheses(
        self,
        investigation_id: UUID,
    ) -> tuple[Hypothesis, ...]:
        """Return all hypotheses belonging to an investigation."""

        with investigation_unit_of_work(self._session_factory) as work:
            self._get_investigation(
                work,
                investigation_id,
            )

            return work.hypotheses.list_for_investigation(investigation_id)

    def _require_unresolved_hypothesis(
        self,
        work: InvestigationUnitOfWork,
        investigation_id: UUID,
        hypothesis_id: UUID,
    ) -> Hypothesis:
        """Prevent modifications to finalized hypotheses."""

        hypothesis = self._get_hypothesis(
            work,
            investigation_id,
            hypothesis_id,
        )

        if hypothesis.status in (
            HypothesisStatus.CONFIRMED,
            HypothesisStatus.ELIMINATED,
        ):
            raise InvestigationRuleError("Finalized hypotheses cannot be modified.")

        return hypothesis

    def _require_confirmed_evidence(
        self,
        work: InvestigationUnitOfWork,
        investigation_id: UUID,
        evidence_id: UUID,
    ) -> Evidence:
        """Require independently reviewed evidence."""

        evidence = self._get_evidence(
            work,
            investigation_id,
            evidence_id,
        )

        if evidence.source == EvidenceSource.AI_GENERATED:
            raise InvestigationRuleError("AI-generated evidence cannot establish a conclusion.")

        if evidence.status != EvidenceStatus.CONFIRMED:
            raise InvestigationRuleError("Only confirmed evidence may support a conclusion.")

        return evidence

    def associate_evidence(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
        evidence_id: UUID,
        supports: bool,
    ) -> Hypothesis:
        """Persist an evidence association and update hypothesis status."""

        with investigation_unit_of_work(self._session_factory) as work:
            investigation = self._require_active_investigation(
                work,
                investigation_id,
            )

            hypothesis = self._require_unresolved_hypothesis(
                work,
                investigation_id,
                hypothesis_id,
            )

            self._require_confirmed_evidence(
                work,
                investigation_id,
                evidence_id,
            )

            if not isinstance(supports, bool):
                raise InvestigationRuleError("Evidence association requires a boolean decision.")

            if (
                evidence_id in hypothesis.supporting_evidence_ids
                or evidence_id in hypothesis.contradicting_evidence_ids
            ):
                raise InvestigationRuleError("Evidence is already associated with this hypothesis.")

            updated = work.associations.associate(
                investigation_id,
                hypothesis_id,
                evidence_id,
                supports,
            )

            self._update_investigation(
                work,
                investigation,
            )

            return updated

    def resolve_hypothesis(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
        status: HypothesisStatus,
        resolved_by: str,
        resolution_notes: str,
    ) -> Hypothesis:
        """Persist a documented hypothesis resolution."""

        with investigation_unit_of_work(self._session_factory) as work:
            investigation = self._require_active_investigation(
                work,
                investigation_id,
            )

            hypothesis = self._require_unresolved_hypothesis(
                work,
                investigation_id,
                hypothesis_id,
            )

            if status not in (
                HypothesisStatus.CONFIRMED,
                HypothesisStatus.ELIMINATED,
            ):
                raise InvestigationRuleError("Invalid hypothesis resolution status.")

            for evidence_id in (
                *hypothesis.supporting_evidence_ids,
                *hypothesis.contradicting_evidence_ids,
            ):
                self._require_confirmed_evidence(
                    work,
                    investigation_id,
                    evidence_id,
                )

            if status == HypothesisStatus.CONFIRMED and not hypothesis.supporting_evidence_ids:
                raise InvestigationRuleError("Confirmation requires supporting evidence.")

            if status == HypothesisStatus.ELIMINATED and not hypothesis.contradicting_evidence_ids:
                raise InvestigationRuleError("Elimination requires contradicting evidence.")

            data = hypothesis.model_dump()

            data.update(
                status=status,
                resolved_by=resolved_by,
                resolution_notes=resolution_notes,
                resolved_at=datetime.now(UTC),
            )

            Hypothesis.model_validate(data)

            resolved = work.hypotheses.resolve(
                investigation_id,
                hypothesis_id,
                status,
                resolved_by,
                resolution_notes,
            )

            self._update_investigation(
                work,
                investigation,
            )

            return resolved

    def resolve_investigation(
        self,
        investigation_id: UUID,
        root_cause_hypothesis_id: UUID,
        resolution_summary: str,
        resolved_by: str,
    ) -> Investigation:
        """Persist an investigation resolution using a confirmed root cause."""

        with investigation_unit_of_work(self._session_factory) as work:
            investigation = self._require_active_investigation(
                work,
                investigation_id,
            )

            if investigation.status != InvestigationStatus.IN_PROGRESS:
                raise InvestigationRuleError("Only active investigations can be resolved.")

            hypothesis = self._get_hypothesis(
                work,
                investigation_id,
                root_cause_hypothesis_id,
            )

            if hypothesis.status != HypothesisStatus.CONFIRMED:
                raise InvestigationRuleError("Root cause hypothesis must be confirmed.")

            if not hypothesis.supporting_evidence_ids:
                raise InvestigationRuleError("Root cause requires confirmed supporting evidence.")

            for evidence_id in (
                *hypothesis.supporting_evidence_ids,
                *hypothesis.contradicting_evidence_ids,
            ):
                self._require_confirmed_evidence(
                    work,
                    investigation_id,
                    evidence_id,
                )

            return self._update_investigation(
                work,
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

        with investigation_unit_of_work(self._session_factory) as work:
            investigation = self._get_investigation(
                work,
                investigation_id,
            )

            if investigation.status != InvestigationStatus.RESOLVED:
                raise InvestigationRuleError("Only resolved investigations can be closed.")

            return self._update_investigation(
                work,
                investigation,
                status=InvestigationStatus.CLOSED,
            )
