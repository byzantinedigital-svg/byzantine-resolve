"""Persistent evidence repository."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from byzantine_resolve.db.models import (
    EvidenceRecord,
    InvestigationRecord,
)
from byzantine_resolve.models.enums import EvidenceSource, EvidenceStatus
from byzantine_resolve.models.evidence import Evidence
from byzantine_resolve.repositories.converters import (
    evidence_from_record,
    evidence_to_record,
)


class EvidenceRepository:
    """Manage evidence persistence within a database session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, evidence: Evidence) -> Evidence:
        """Persist new, unverified evidence."""
        investigation = self._session.get(
            InvestigationRecord,
            evidence.investigation_id,
        )

        if investigation is None:
            raise LookupError("Investigation not found.")

        if investigation.status in ("resolved", "closed"):
            raise ValueError("Cannot add evidence to a finalized investigation.")

        if evidence.status != EvidenceStatus.UNVERIFIED:
            raise ValueError("New evidence must be unverified.")

        if any(
            value is not None
            for value in (
                evidence.verified_by,
                evidence.verification_notes,
                evidence.verified_at,
            )
        ):
            raise ValueError("New evidence cannot contain verification details.")

        record = evidence_to_record(evidence)

        self._session.add(record)
        self._session.flush()

        return evidence_from_record(record)

    def get(
        self,
        investigation_id: UUID,
        evidence_id: UUID,
    ) -> Evidence | None:
        """Retrieve evidence belonging to a specific investigation."""
        statement = select(EvidenceRecord).where(
            EvidenceRecord.id == evidence_id,
            EvidenceRecord.investigation_id == investigation_id,
        )

        record = self._session.scalars(statement).one_or_none()

        if record is None:
            return None

        return evidence_from_record(record)

    def list_for_investigation(
        self,
        investigation_id: UUID,
    ) -> tuple[Evidence, ...]:
        """Retrieve evidence in deterministic creation order."""
        investigation = self._session.get(
            InvestigationRecord,
            investigation_id,
        )

        if investigation is None:
            raise LookupError("Investigation not found.")

        statement = (
            select(EvidenceRecord)
            .where(EvidenceRecord.investigation_id == investigation_id)
            .order_by(
                EvidenceRecord.created_at,
                EvidenceRecord.id,
            )
        )

        records = self._session.scalars(statement).all()

        return tuple(evidence_from_record(record) for record in records)

    def verify(
        self,
        investigation_id: UUID,
        evidence_id: UUID,
        status: EvidenceStatus,
        verified_by: str,
        verification_notes: str,
    ) -> Evidence:
        """Record a controlled evidence verification decision."""
        investigation = self._session.get(
            InvestigationRecord,
            investigation_id,
        )

        if investigation is None:
            raise LookupError("Investigation not found.")

        if investigation.status in ("resolved", "closed"):
            raise ValueError("Cannot verify evidence in a finalized investigation.")

        statement = select(EvidenceRecord).where(
            EvidenceRecord.id == evidence_id,
            EvidenceRecord.investigation_id == investigation_id,
        )

        record = self._session.scalars(statement).one_or_none()

        if record is None:
            raise LookupError("Evidence not found in this investigation.")

        current = evidence_from_record(record)

        if current.source == EvidenceSource.AI_GENERATED:
            raise ValueError("AI-generated evidence requires independent evidence.")

        if current.status != EvidenceStatus.UNVERIFIED:
            raise ValueError("Evidence has already been reviewed.")

        if status not in (
            EvidenceStatus.CONFIRMED,
            EvidenceStatus.CONTRADICTED,
        ):
            raise ValueError("Invalid evidence verification status.")

        if not verified_by.strip():
            raise ValueError("Verifier identity is required.")

        if not verification_notes.strip():
            raise ValueError("Verification notes are required.")

        data = current.model_dump()

        data.update(
            status=status,
            verified_by=verified_by,
            verification_notes=verification_notes,
            verified_at=datetime.now(UTC),
        )

        verified = Evidence.model_validate(data)
        updated = evidence_to_record(verified)

        record.status = updated.status
        record.verified_by = updated.verified_by
        record.verification_notes = updated.verification_notes
        record.verified_at = updated.verified_at

        self._session.flush()

        return evidence_from_record(record)
