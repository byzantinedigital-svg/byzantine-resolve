"""Tests for database timestamp conversion utilities."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from byzantine_resolve.repositories.converters import (
    from_database_datetime,
    optional_from_database_datetime,
    optional_to_database_datetime,
    to_database_datetime,
)


def test_utc_timestamp_preserved():
    value = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)

    assert to_database_datetime(value) == value


def test_non_utc_timestamp_normalized():
    value = datetime(
        2026,
        12,
        8,
        12,
        0,
        tzinfo=timezone(timedelta(hours=-6)),
    )

    result = to_database_datetime(value)

    assert result.hour == 18
    assert result.tzinfo == UTC


def test_naive_timestamp_rejected_before_storage():
    value = datetime(2026, 12, 8, 12, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        to_database_datetime(value)


def test_sqlite_timestamp_restored_to_utc():
    value = datetime(2026, 12, 8, 12, 0)

    result = from_database_datetime(value)

    assert result.tzinfo == UTC
    assert result.hour == 12


def test_aware_database_timestamp_normalized():
    value = datetime(
        2026,
        12,
        8,
        12,
        0,
        tzinfo=timezone(timedelta(hours=-6)),
    )

    result = from_database_datetime(value)

    assert result.hour == 18
    assert result.tzinfo == UTC


def test_optional_storage_timestamp_accepts_none():
    assert optional_to_database_datetime(None) is None


def test_optional_retrieval_timestamp_accepts_none():
    assert optional_from_database_datetime(None) is None


def test_optional_storage_timestamp_preserved():
    value = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)

    assert optional_to_database_datetime(value) == value


def test_optional_retrieval_timestamp_restored():
    value = datetime(2026, 12, 8, 12, 0)

    result = optional_from_database_datetime(value)

    assert result.tzinfo == UTC


def test_investigation_to_record():
    from byzantine_resolve.models.enums import InvestigationCategory
    from byzantine_resolve.models.investigation import Investigation
    from byzantine_resolve.repositories.converters import (
        investigation_to_record,
    )

    investigation = Investigation(
        title="DNS troubleshooting",
        description="User cannot resolve domain names.",
        category=InvestigationCategory.IT_SUPPORT,
    )

    record = investigation_to_record(investigation)

    assert record.id == investigation.id
    assert record.title == investigation.title
    assert record.description == investigation.description
    assert record.category == "it_support"
    assert record.mode == "learning"
    assert record.status == "open"
    assert record.severity == "medium"
    assert record.created_at == investigation.created_at
    assert record.updated_at == investigation.updated_at


def test_investigation_round_trip():
    from byzantine_resolve.models.enums import (
        InvestigationCategory,
        InvestigationMode,
        Severity,
    )
    from byzantine_resolve.models.investigation import Investigation
    from byzantine_resolve.repositories.converters import (
        investigation_from_record,
        investigation_to_record,
    )

    original = Investigation(
        title="Suspicious authentication",
        description="Unexpected account login detected.",
        category=InvestigationCategory.CYBERSECURITY,
        mode=InvestigationMode.PROFESSIONAL,
        severity=Severity.HIGH,
    )

    record = investigation_to_record(original)
    restored = investigation_from_record(record)

    assert restored == original


def test_investigation_related_ids_preserved():
    from uuid import uuid4

    from byzantine_resolve.models.enums import InvestigationCategory
    from byzantine_resolve.models.investigation import Investigation
    from byzantine_resolve.repositories.converters import (
        investigation_from_record,
        investigation_to_record,
    )

    original = Investigation(
        title="Network investigation",
        description="Investigating connectivity issues.",
        category=InvestigationCategory.IT_SUPPORT,
        evidence_ids=(uuid4(), uuid4()),
        hypothesis_ids=(uuid4(),),
    )

    record = investigation_to_record(original)

    restored = investigation_from_record(
        record,
        evidence_ids=original.evidence_ids,
        hypothesis_ids=original.hypothesis_ids,
    )

    assert restored == original


def test_resolved_investigation_round_trip():
    from uuid import uuid4

    from byzantine_resolve.models.enums import (
        InvestigationCategory,
        InvestigationStatus,
    )
    from byzantine_resolve.models.investigation import Investigation
    from byzantine_resolve.repositories.converters import (
        investigation_from_record,
        investigation_to_record,
    )

    now = datetime.now(UTC)
    hypothesis_id = uuid4()

    original = Investigation(
        title="Resolved DNS issue",
        description="Incorrect DNS configuration.",
        category=InvestigationCategory.IT_SUPPORT,
        status=InvestigationStatus.RESOLVED,
        evidence_ids=(uuid4(),),
        hypothesis_ids=(hypothesis_id,),
        root_cause_hypothesis_id=hypothesis_id,
        resolution_summary="Corrected DNS configuration.",
        resolved_by="Test analyst",
        created_at=now,
        updated_at=now,
        resolved_at=now,
    )

    record = investigation_to_record(original)

    restored = investigation_from_record(
        record,
        evidence_ids=original.evidence_ids,
        hypothesis_ids=original.hypothesis_ids,
    )

    assert restored == original


def test_invalid_stored_investigation_rejected():
    from pydantic import ValidationError

    from byzantine_resolve.models.enums import InvestigationCategory
    from byzantine_resolve.models.investigation import Investigation
    from byzantine_resolve.repositories.converters import (
        investigation_from_record,
        investigation_to_record,
    )

    original = Investigation(
        title="Invalid record test",
        description="Testing stored data validation.",
        category=InvestigationCategory.IT_SUPPORT,
    )

    record = investigation_to_record(original)
    record.status = "invalid_status"

    with pytest.raises(ValidationError):
        investigation_from_record(record)


def test_investigation_restores_sqlite_timestamps():
    from byzantine_resolve.models.enums import InvestigationCategory
    from byzantine_resolve.models.investigation import Investigation
    from byzantine_resolve.repositories.converters import (
        investigation_from_record,
        investigation_to_record,
    )

    original = Investigation(
        title="Timestamp restoration",
        description="Testing SQLite timestamp behavior.",
        category=InvestigationCategory.IT_SUPPORT,
    )

    record = investigation_to_record(original)

    record.created_at = record.created_at.replace(tzinfo=None)
    record.updated_at = record.updated_at.replace(tzinfo=None)

    restored = investigation_from_record(record)

    assert restored.created_at.tzinfo == UTC
    assert restored.updated_at.tzinfo == UTC
    assert restored == original


def make_test_evidence(**overrides):
    from uuid import uuid4

    from byzantine_resolve.models.evidence import Evidence

    values = {
        "investigation_id": uuid4(),
        "title": "DNS lookup output",
        "description": "DNS query returned a timeout.",
        "source": "command_output",
        "source_reference": "nslookup example.com",
    }

    values.update(overrides)

    return Evidence(**values)


def test_evidence_to_record():
    from byzantine_resolve.repositories.converters import (
        evidence_to_record,
    )

    original = make_test_evidence()
    record = evidence_to_record(original)

    assert record.id == original.id
    assert record.investigation_id == original.investigation_id
    assert record.title == original.title
    assert record.description == original.description
    assert record.source == "command_output"
    assert record.source_reference == original.source_reference
    assert record.status == "unverified"
    assert record.created_at == original.created_at


def test_evidence_round_trip():
    from byzantine_resolve.repositories.converters import (
        evidence_from_record,
        evidence_to_record,
    )

    original = make_test_evidence()

    restored = evidence_from_record(evidence_to_record(original))

    assert restored == original


@pytest.mark.parametrize(
    "status",
    ["confirmed", "contradicted"],
)
def test_reviewed_evidence_round_trip(status):
    from byzantine_resolve.repositories.converters import (
        evidence_from_record,
        evidence_to_record,
    )

    now = datetime.now(UTC)

    original = make_test_evidence(
        status=status,
        created_at=now,
        verified_by="Test analyst",
        verification_notes="Independently reviewed command output.",
        verified_at=now,
    )

    restored = evidence_from_record(evidence_to_record(original))

    assert restored == original


def test_unverified_ai_evidence_round_trip():
    from byzantine_resolve.repositories.converters import (
        evidence_from_record,
        evidence_to_record,
    )

    original = make_test_evidence(
        source="ai_generated",
        source_reference="Demo AI provider",
    )

    restored = evidence_from_record(evidence_to_record(original))

    assert restored == original
    assert restored.status.value == "unverified"


@pytest.mark.parametrize(
    "status",
    ["confirmed", "contradicted"],
)
def test_verified_ai_record_rejected(status):
    from pydantic import ValidationError

    from byzantine_resolve.repositories.converters import (
        evidence_from_record,
        evidence_to_record,
    )

    original = make_test_evidence(
        source="ai_generated",
        source_reference="Demo AI provider",
    )

    record = evidence_to_record(original)

    record.status = status
    record.verified_by = "Test analyst"
    record.verification_notes = "Invalid AI verification."
    record.verified_at = datetime.now(UTC)

    with pytest.raises(ValidationError):
        evidence_from_record(record)


def test_missing_verification_details_rejected():
    from pydantic import ValidationError

    from byzantine_resolve.repositories.converters import (
        evidence_from_record,
        evidence_to_record,
    )

    original = make_test_evidence()
    record = evidence_to_record(original)

    record.status = "confirmed"

    with pytest.raises(ValidationError):
        evidence_from_record(record)


def test_evidence_restores_sqlite_timestamps():
    from byzantine_resolve.repositories.converters import (
        evidence_from_record,
        evidence_to_record,
    )

    now = datetime.now(UTC)

    original = make_test_evidence(
        status="confirmed",
        created_at=now,
        verified_by="Test analyst",
        verification_notes="Verified command output.",
        verified_at=now,
    )

    record = evidence_to_record(original)

    record.created_at = record.created_at.replace(tzinfo=None)
    record.verified_at = record.verified_at.replace(tzinfo=None)

    restored = evidence_from_record(record)

    assert restored.created_at.tzinfo == UTC
    assert restored.verified_at.tzinfo == UTC
    assert restored == original


def test_invalid_evidence_source_rejected():
    from pydantic import ValidationError

    from byzantine_resolve.repositories.converters import (
        evidence_from_record,
        evidence_to_record,
    )

    original = make_test_evidence()
    record = evidence_to_record(original)

    record.source = "invalid_source"

    with pytest.raises(ValidationError):
        evidence_from_record(record)


def make_test_hypothesis(**overrides):
    from uuid import uuid4

    from byzantine_resolve.models.hypothesis import Hypothesis

    values = {
        "investigation_id": uuid4(),
        "title": "Incorrect DNS configuration",
        "description": "The workstation uses an incorrect DNS server.",
    }

    values.update(overrides)

    return Hypothesis(**values)


def test_hypothesis_to_record():
    from byzantine_resolve.repositories.converters import (
        hypothesis_to_record,
    )

    original = make_test_hypothesis()
    record = hypothesis_to_record(original)

    assert record.id == original.id
    assert record.investigation_id == original.investigation_id
    assert record.title == original.title
    assert record.description == original.description
    assert record.status == "proposed"
    assert record.created_at == original.created_at


def test_hypothesis_round_trip():
    from byzantine_resolve.repositories.converters import (
        hypothesis_from_record,
        hypothesis_to_record,
    )

    original = make_test_hypothesis()

    restored = hypothesis_from_record(hypothesis_to_record(original))

    assert restored == original


def test_hypothesis_evidence_references_preserved():
    from uuid import uuid4

    from byzantine_resolve.repositories.converters import (
        hypothesis_from_record,
        hypothesis_to_record,
    )

    original = make_test_hypothesis(
        status="under_investigation",
        supporting_evidence_ids=(uuid4(),),
        contradicting_evidence_ids=(uuid4(),),
    )

    restored = hypothesis_from_record(
        hypothesis_to_record(original),
        supporting_evidence_ids=original.supporting_evidence_ids,
        contradicting_evidence_ids=original.contradicting_evidence_ids,
    )

    assert restored == original


@pytest.mark.parametrize(
    "status",
    ["confirmed", "eliminated"],
)
def test_resolved_hypothesis_round_trip(status):
    from uuid import uuid4

    from byzantine_resolve.repositories.converters import (
        hypothesis_from_record,
        hypothesis_to_record,
    )

    now = datetime.now(UTC)

    original = make_test_hypothesis(
        status=status,
        supporting_evidence_ids=((uuid4(),) if status == "confirmed" else ()),
        contradicting_evidence_ids=((uuid4(),) if status == "eliminated" else ()),
        created_at=now,
        resolved_by="Test analyst",
        resolution_notes="Reviewed independent evidence.",
        resolved_at=now,
    )

    restored = hypothesis_from_record(
        hypothesis_to_record(original),
        supporting_evidence_ids=original.supporting_evidence_ids,
        contradicting_evidence_ids=original.contradicting_evidence_ids,
    )

    assert restored == original


@pytest.mark.parametrize(
    "status",
    ["supported", "confirmed", "eliminated"],
)
def test_hypothesis_missing_required_evidence_rejected(status):
    from pydantic import ValidationError

    from byzantine_resolve.repositories.converters import (
        hypothesis_from_record,
        hypothesis_to_record,
    )

    record = hypothesis_to_record(make_test_hypothesis())

    record.status = status
    record.resolved_by = "Test analyst"
    record.resolution_notes = "Attempted unsupported conclusion."
    record.resolved_at = datetime.now(UTC)

    with pytest.raises(ValidationError):
        hypothesis_from_record(record)


def test_hypothesis_conflicting_evidence_reference_rejected():
    from uuid import uuid4

    from pydantic import ValidationError

    from byzantine_resolve.repositories.converters import (
        hypothesis_from_record,
        hypothesis_to_record,
    )

    evidence_id = uuid4()

    record = hypothesis_to_record(make_test_hypothesis())

    with pytest.raises(ValidationError):
        hypothesis_from_record(
            record,
            supporting_evidence_ids=(evidence_id,),
            contradicting_evidence_ids=(evidence_id,),
        )


def test_hypothesis_invalid_status_rejected():
    from pydantic import ValidationError

    from byzantine_resolve.repositories.converters import (
        hypothesis_from_record,
        hypothesis_to_record,
    )

    record = hypothesis_to_record(make_test_hypothesis())

    record.status = "invalid_status"

    with pytest.raises(ValidationError):
        hypothesis_from_record(record)


def test_hypothesis_restores_sqlite_timestamps():
    from uuid import uuid4

    from byzantine_resolve.repositories.converters import (
        hypothesis_from_record,
        hypothesis_to_record,
    )

    now = datetime.now(UTC)

    original = make_test_hypothesis(
        status="confirmed",
        supporting_evidence_ids=(uuid4(),),
        created_at=now,
        resolved_by="Test analyst",
        resolution_notes="Verified root cause.",
        resolved_at=now,
    )

    record = hypothesis_to_record(original)

    record.created_at = record.created_at.replace(tzinfo=None)
    record.resolved_at = record.resolved_at.replace(tzinfo=None)

    restored = hypothesis_from_record(
        record,
        supporting_evidence_ids=original.supporting_evidence_ids,
    )

    assert restored.created_at.tzinfo == UTC
    assert restored.resolved_at.tzinfo == UTC
    assert restored == original


def test_hypothesis_missing_resolution_documentation_rejected():
    from uuid import uuid4

    from pydantic import ValidationError

    from byzantine_resolve.repositories.converters import (
        hypothesis_from_record,
        hypothesis_to_record,
    )

    record = hypothesis_to_record(make_test_hypothesis())

    record.status = "confirmed"

    with pytest.raises(ValidationError):
        hypothesis_from_record(
            record,
            supporting_evidence_ids=(uuid4(),),
        )
