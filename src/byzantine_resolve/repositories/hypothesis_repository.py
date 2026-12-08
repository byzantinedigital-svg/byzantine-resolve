"""Persistent hypothesis repository."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from byzantine_resolve.db.models import (
    EvidenceAssociationRecord,
    EvidenceRecord,
    HypothesisRecord,
    InvestigationRecord,
)
from byzantine_resolve.models.enums import HypothesisStatus
from byzantine_resolve.models.hypothesis import Hypothesis
from byzantine_resolve.repositories.converters import (
    hypothesis_from_record,
    hypothesis_to_record,
)


class HypothesisRepository:
    """Manage hypothesis persistence within a database session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, hypothesis: Hypothesis) -> Hypothesis:
        """Persist a new proposed hypothesis."""
        investigation = self._session.get(
            InvestigationRecord,
            hypothesis.investigation_id,
        )

        if investigation is None:
            raise LookupError("Investigation not found.")

        if investigation.status in ("resolved", "closed"):
            raise ValueError("Cannot add hypotheses to a finalized investigation.")

        if hypothesis.status != HypothesisStatus.PROPOSED:
            raise ValueError("New hypotheses must be proposed.")

        if hypothesis.supporting_evidence_ids or hypothesis.contradicting_evidence_ids:
            raise ValueError("New hypotheses cannot contain evidence references.")

        if any(
            value is not None
            for value in (
                hypothesis.resolution_notes,
                hypothesis.resolved_by,
                hypothesis.resolved_at,
            )
        ):
            raise ValueError("New hypotheses cannot contain resolution details.")

        record = hypothesis_to_record(hypothesis)

        self._session.add(record)
        self._session.flush()

        return self._to_domain(record)

    def get(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
    ) -> Hypothesis | None:
        """Retrieve a hypothesis within its investigation."""
        statement = select(HypothesisRecord).where(
            HypothesisRecord.id == hypothesis_id,
            HypothesisRecord.investigation_id == investigation_id,
        )

        record = self._session.scalars(statement).one_or_none()

        if record is None:
            return None

        return self._to_domain(record)

    def list_for_investigation(
        self,
        investigation_id: UUID,
    ) -> tuple[Hypothesis, ...]:
        """Retrieve hypotheses in deterministic creation order."""
        investigation = self._session.get(
            InvestigationRecord,
            investigation_id,
        )

        if investigation is None:
            raise LookupError("Investigation not found.")

        statement = (
            select(HypothesisRecord)
            .where(HypothesisRecord.investigation_id == investigation_id)
            .order_by(
                HypothesisRecord.created_at,
                HypothesisRecord.id,
            )
        )

        records = self._session.scalars(statement).all()

        return tuple(self._to_domain(record) for record in records)

    def _to_domain(
        self,
        record: HypothesisRecord,
    ) -> Hypothesis:
        """Reconstruct a hypothesis with stored evidence associations."""
        statement = (
            select(EvidenceAssociationRecord)
            .join(
                EvidenceRecord,
                EvidenceRecord.id == EvidenceAssociationRecord.evidence_id,
            )
            .where(
                EvidenceAssociationRecord.hypothesis_id == record.id,
                EvidenceAssociationRecord.investigation_id == record.investigation_id,
            )
            .order_by(
                EvidenceRecord.created_at,
                EvidenceRecord.id,
            )
        )

        associations = self._session.scalars(statement).all()

        supporting_ids = tuple(
            association.evidence_id
            for association in associations
            if association.relationship == "supporting"
        )

        contradicting_ids = tuple(
            association.evidence_id
            for association in associations
            if association.relationship == "contradicting"
        )

        return hypothesis_from_record(
            record,
            supporting_evidence_ids=supporting_ids,
            contradicting_evidence_ids=contradicting_ids,
        )

    def _require_mutable_record(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
    ) -> HypothesisRecord:
        """Require an active investigation and unresolved hypothesis."""
        investigation = self._session.get(
            InvestigationRecord,
            investigation_id,
        )

        if investigation is None:
            raise LookupError("Investigation not found.")

        if investigation.status in ("resolved", "closed"):
            raise ValueError("Cannot modify hypotheses in a finalized investigation.")

        statement = select(HypothesisRecord).where(
            HypothesisRecord.id == hypothesis_id,
            HypothesisRecord.investigation_id == investigation_id,
        )

        record = self._session.scalars(statement).one_or_none()

        if record is None:
            raise LookupError("Hypothesis not found in this investigation.")

        if record.status in ("confirmed", "eliminated"):
            raise ValueError("Finalized hypotheses cannot be modified.")

        return record

    def refresh_status(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
    ) -> Hypothesis:
        """Update hypothesis status using stored evidence associations."""
        record = self._require_mutable_record(
            investigation_id,
            hypothesis_id,
        )

        current = self._to_domain(record)

        if current.supporting_evidence_ids and not current.contradicting_evidence_ids:
            status = HypothesisStatus.SUPPORTED
        elif current.supporting_evidence_ids or current.contradicting_evidence_ids:
            status = HypothesisStatus.UNDER_INVESTIGATION
        else:
            status = HypothesisStatus.PROPOSED

        data = current.model_dump()
        data["status"] = status

        updated = Hypothesis.model_validate(data)

        record.status = updated.status.value

        self._session.flush()

        return self._to_domain(record)

    def resolve(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
        status: HypothesisStatus,
        resolved_by: str,
        resolution_notes: str,
    ) -> Hypothesis:
        """Confirm or eliminate an evidence-backed hypothesis."""
        record = self._require_mutable_record(
            investigation_id,
            hypothesis_id,
        )

        current = self._to_domain(record)

        if status not in (
            HypothesisStatus.CONFIRMED,
            HypothesisStatus.ELIMINATED,
        ):
            raise ValueError("Invalid hypothesis resolution status.")

        if not resolved_by.strip():
            raise ValueError("Resolver identity is required.")

        if not resolution_notes.strip():
            raise ValueError("Resolution notes are required.")

        if status == HypothesisStatus.CONFIRMED and not current.supporting_evidence_ids:
            raise ValueError("Confirmation requires supporting evidence.")

        if status == HypothesisStatus.ELIMINATED and not current.contradicting_evidence_ids:
            raise ValueError("Elimination requires contradicting evidence.")

        data = current.model_dump()

        data.update(
            status=status,
            resolved_by=resolved_by,
            resolution_notes=resolution_notes,
            resolved_at=datetime.now(UTC),
        )

        resolved = Hypothesis.model_validate(data)
        updated = hypothesis_to_record(resolved)

        record.status = updated.status
        record.resolved_by = updated.resolved_by
        record.resolution_notes = updated.resolution_notes
        record.resolved_at = updated.resolved_at

        self._session.flush()

        return self._to_domain(record)
