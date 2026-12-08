"""Persistent investigation repository."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from byzantine_resolve.db.models import (
    EvidenceRecord,
    HypothesisRecord,
    InvestigationRecord,
)
from byzantine_resolve.models.investigation import Investigation
from byzantine_resolve.repositories.converters import (
    investigation_from_record,
    investigation_to_record,
)


class InvestigationRepository:
    """Manage investigation persistence within a database session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, investigation: Investigation) -> Investigation:
        """Persist a new investigation."""
        if investigation.evidence_ids or investigation.hypothesis_ids:
            raise ValueError("New investigations cannot contain existing record references.")

        if investigation.root_cause_hypothesis_id is not None:
            raise ValueError("New investigations cannot contain a root cause reference.")

        record = investigation_to_record(investigation)

        self._session.add(record)
        self._session.flush()

        return self._to_domain(record)

    def get(
        self,
        investigation_id: UUID,
    ) -> Investigation | None:
        """Retrieve an investigation by its unique identifier."""
        record = self._session.get(
            InvestigationRecord,
            investigation_id,
        )

        if record is None:
            return None

        return self._to_domain(record)

    def list_all(self) -> tuple[Investigation, ...]:
        """Retrieve investigations in deterministic creation order."""
        statement = select(InvestigationRecord).order_by(
            InvestigationRecord.created_at,
            InvestigationRecord.id,
        )

        records = self._session.scalars(statement).all()

        return tuple(self._to_domain(record) for record in records)

    def _to_domain(
        self,
        record: InvestigationRecord,
    ) -> Investigation:
        """Reconstruct an investigation with its related record IDs."""
        evidence_statement = (
            select(EvidenceRecord.id)
            .where(EvidenceRecord.investigation_id == record.id)
            .order_by(
                EvidenceRecord.created_at,
                EvidenceRecord.id,
            )
        )

        hypothesis_statement = (
            select(HypothesisRecord.id)
            .where(HypothesisRecord.investigation_id == record.id)
            .order_by(
                HypothesisRecord.created_at,
                HypothesisRecord.id,
            )
        )

        evidence_ids = tuple(self._session.scalars(evidence_statement).all())

        hypothesis_ids = tuple(self._session.scalars(hypothesis_statement).all())

        return investigation_from_record(
            record,
            evidence_ids=evidence_ids,
            hypothesis_ids=hypothesis_ids,
        )

    def update(
        self,
        investigation: Investigation,
    ) -> Investigation:
        """Update an existing investigation without replacing its identity."""
        record = self._session.get(
            InvestigationRecord,
            investigation.id,
        )

        if record is None:
            raise LookupError("Investigation not found.")

        current = self._to_domain(record)

        if investigation.created_at != current.created_at:
            raise ValueError("Investigation creation timestamp cannot be changed.")

        if investigation.updated_at < current.updated_at:
            raise ValueError("Investigation update timestamp cannot move backward.")

        if set(investigation.evidence_ids) != set(current.evidence_ids):
            raise ValueError("Evidence references must match stored evidence records.")

        if set(investigation.hypothesis_ids) != set(current.hypothesis_ids):
            raise ValueError("Hypothesis references must match stored hypothesis records.")

        updated = investigation_to_record(investigation)

        record.title = updated.title
        record.description = updated.description
        record.category = updated.category
        record.mode = updated.mode
        record.status = updated.status
        record.severity = updated.severity
        record.updated_at = updated.updated_at
        record.root_cause_hypothesis_id = updated.root_cause_hypothesis_id
        record.resolution_summary = updated.resolution_summary
        record.resolved_by = updated.resolved_by
        record.resolved_at = updated.resolved_at

        self._session.flush()

        return self._to_domain(record)
