"""Domain model and database record conversion utilities."""

from datetime import UTC, datetime
from uuid import UUID

from byzantine_resolve.db.models import EvidenceRecord, HypothesisRecord, InvestigationRecord
from byzantine_resolve.models.evidence import Evidence
from byzantine_resolve.models.hypothesis import Hypothesis
from byzantine_resolve.models.investigation import Investigation


def to_database_datetime(value: datetime) -> datetime:
    """Normalize an aware datetime to UTC before storage."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Database timestamps must be timezone-aware.")

    return value.astimezone(UTC)


def from_database_datetime(value: datetime) -> datetime:
    """Restore UTC timezone information from SQLite timestamps."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)

    return value.astimezone(UTC)


def optional_to_database_datetime(
    value: datetime | None,
) -> datetime | None:
    """Normalize an optional timestamp before storage."""
    if value is None:
        return None

    return to_database_datetime(value)


def optional_from_database_datetime(
    value: datetime | None,
) -> datetime | None:
    """Restore an optional timestamp from database storage."""
    if value is None:
        return None

    return from_database_datetime(value)


def investigation_to_record(
    investigation: Investigation,
) -> InvestigationRecord:
    """Convert a validated investigation into a database record."""
    return InvestigationRecord(
        id=investigation.id,
        title=investigation.title,
        description=investigation.description,
        category=investigation.category.value,
        investigation_type=investigation.investigation_type.value,
        mode=investigation.mode.value,
        status=investigation.status.value,
        severity=investigation.severity.value,
        created_at=to_database_datetime(investigation.created_at),
        updated_at=to_database_datetime(investigation.updated_at),
        root_cause_hypothesis_id=investigation.root_cause_hypothesis_id,
        resolution_summary=investigation.resolution_summary,
        resolved_by=investigation.resolved_by,
        resolved_at=optional_to_database_datetime(investigation.resolved_at),
    )


def investigation_from_record(
    record: InvestigationRecord,
    evidence_ids: tuple[UUID, ...] = (),
    hypothesis_ids: tuple[UUID, ...] = (),
) -> Investigation:
    """Reconstruct and validate an investigation from storage."""
    return Investigation(
        id=record.id,
        title=record.title,
        description=record.description,
        category=record.category,
        investigation_type=record.investigation_type,
        mode=record.mode,
        status=record.status,
        severity=record.severity,
        evidence_ids=evidence_ids,
        hypothesis_ids=hypothesis_ids,
        created_at=from_database_datetime(record.created_at),
        updated_at=from_database_datetime(record.updated_at),
        root_cause_hypothesis_id=record.root_cause_hypothesis_id,
        resolution_summary=record.resolution_summary,
        resolved_by=record.resolved_by,
        resolved_at=optional_from_database_datetime(record.resolved_at),
    )


def evidence_to_record(evidence: Evidence) -> EvidenceRecord:
    """Convert validated evidence into a database record."""
    return EvidenceRecord(
        id=evidence.id,
        investigation_id=evidence.investigation_id,
        title=evidence.title,
        description=evidence.description,
        source=evidence.source.value,
        source_reference=evidence.source_reference,
        status=evidence.status.value,
        created_at=to_database_datetime(evidence.created_at),
        verified_by=evidence.verified_by,
        verification_notes=evidence.verification_notes,
        verified_at=optional_to_database_datetime(evidence.verified_at),
    )


def evidence_from_record(record: EvidenceRecord) -> Evidence:
    """Reconstruct and validate evidence from database storage."""
    return Evidence(
        id=record.id,
        investigation_id=record.investigation_id,
        title=record.title,
        description=record.description,
        source=record.source,
        source_reference=record.source_reference,
        status=record.status,
        created_at=from_database_datetime(record.created_at),
        verified_by=record.verified_by,
        verification_notes=record.verification_notes,
        verified_at=optional_from_database_datetime(record.verified_at),
    )


def hypothesis_to_record(
    hypothesis: Hypothesis,
) -> HypothesisRecord:
    """Convert a validated hypothesis into a database record."""
    return HypothesisRecord(
        id=hypothesis.id,
        investigation_id=hypothesis.investigation_id,
        title=hypothesis.title,
        description=hypothesis.description,
        status=hypothesis.status.value,
        created_at=to_database_datetime(hypothesis.created_at),
        resolution_notes=hypothesis.resolution_notes,
        resolved_by=hypothesis.resolved_by,
        resolved_at=optional_to_database_datetime(hypothesis.resolved_at),
    )


def hypothesis_from_record(
    record: HypothesisRecord,
    supporting_evidence_ids: tuple[UUID, ...] = (),
    contradicting_evidence_ids: tuple[UUID, ...] = (),
) -> Hypothesis:
    """Reconstruct and validate a stored hypothesis."""
    return Hypothesis(
        id=record.id,
        investigation_id=record.investigation_id,
        title=record.title,
        description=record.description,
        status=record.status,
        supporting_evidence_ids=supporting_evidence_ids,
        contradicting_evidence_ids=contradicting_evidence_ids,
        created_at=from_database_datetime(record.created_at),
        resolution_notes=record.resolution_notes,
        resolved_by=record.resolved_by,
        resolved_at=optional_from_database_datetime(record.resolved_at),
    )
