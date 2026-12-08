"""Automated evidence repository persistence tests."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.models import Base
from byzantine_resolve.db.session import (
    create_session_factory,
    database_session,
)
from byzantine_resolve.models.evidence import Evidence
from byzantine_resolve.models.investigation import Investigation
from byzantine_resolve.repositories.evidence_repository import (
    EvidenceRepository,
)
from byzantine_resolve.repositories.investigation_repository import (
    InvestigationRepository,
)


@pytest.fixture(params=["metadata", "migration"])
def engine(request, tmp_path, monkeypatch):
    if request.param == "metadata":
        database_engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(database_engine)
    else:
        database_path = tmp_path / "evidence_repository.db"
        database_url = f"sqlite:///{database_path.as_posix()}"

        monkeypatch.setenv(
            "BYZANTINE_DATABASE_URL",
            database_url,
        )

        project_root = Path(__file__).resolve().parents[1]

        config = Config(str(project_root / "alembic.ini"))

        config.set_main_option(
            "script_location",
            str(project_root / "migrations"),
        )

        command.upgrade(config, "head")

        database_engine = create_database_engine(database_url)

    try:
        yield database_engine
    finally:
        database_engine.dispose()


@pytest.fixture
def session_factory(engine):
    return create_session_factory(engine)


def create_investigation(session_factory):
    investigation = Investigation(
        title="DNS investigation",
        description="User cannot resolve domain names.",
        category="it_support",
    )

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(investigation)

    return investigation


@pytest.fixture
def investigation(session_factory):
    return create_investigation(session_factory)


def make_evidence(investigation_id, **overrides):
    values = {
        "investigation_id": investigation_id,
        "title": "DNS lookup output",
        "description": "DNS query returned a timeout.",
        "source": "command_output",
        "source_reference": "nslookup example.com",
    }

    values.update(overrides)

    return Evidence(**values)


def test_add_evidence(session_factory, investigation):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        stored = EvidenceRepository(session).add(original)

        assert stored == original


def test_retrieve_evidence_from_new_session(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with database_session(session_factory) as session:
        restored = EvidenceRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == original
        assert restored.created_at.tzinfo == UTC


def test_missing_evidence_returns_none(
    session_factory,
    investigation,
):
    with database_session(session_factory) as session:
        assert (
            EvidenceRepository(session).get(
                investigation.id,
                uuid4(),
            )
            is None
        )


def test_cross_investigation_evidence_isolation(
    session_factory,
    investigation,
):
    other = create_investigation(session_factory)
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with database_session(session_factory) as session:
        repository = EvidenceRepository(session)

        assert repository.get(other.id, original.id) is None
        assert repository.list_for_investigation(other.id) == ()
        assert (
            repository.get(
                investigation.id,
                original.id,
            )
            == original
        )


def test_empty_evidence_list(session_factory, investigation):
    with database_session(session_factory) as session:
        assert EvidenceRepository(session).list_for_investigation(investigation.id) == ()


def test_evidence_list_creation_order(
    session_factory,
    investigation,
):
    now = datetime.now(UTC)

    first = make_evidence(
        investigation.id,
        title="First evidence",
        created_at=now,
    )

    second = make_evidence(
        investigation.id,
        title="Second evidence",
        created_at=now + timedelta(seconds=1),
    )

    with database_session(session_factory) as session:
        repository = EvidenceRepository(session)

        repository.add(second)
        repository.add(first)

    with database_session(session_factory) as session:
        assert EvidenceRepository(session).list_for_investigation(investigation.id) == (
            first,
            second,
        )


def test_orphan_evidence_rejected(session_factory):
    original = make_evidence(uuid4())

    with (
        pytest.raises(LookupError, match="Investigation not found"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).add(original)


def test_duplicate_evidence_rejected(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).add(original)


def test_preverified_evidence_rejected(
    session_factory,
    investigation,
):
    now = datetime.now(UTC)

    original = make_evidence(
        investigation.id,
        status="confirmed",
        created_at=now,
        verified_by="Test analyst",
        verification_notes="Already verified.",
        verified_at=now,
    )

    with (
        pytest.raises(ValueError, match="must be unverified"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).add(original)


def test_unverified_evidence_with_metadata_rejected(
    session_factory,
    investigation,
):
    original = make_evidence(
        investigation.id,
        verified_by="Test analyst",
    )

    with (
        pytest.raises(ValueError, match="verification details"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).add(original)


def test_unverified_ai_evidence_allowed(
    session_factory,
    investigation,
):
    original = make_evidence(
        investigation.id,
        source="ai_generated",
        source_reference="Demo AI provider",
    )

    with database_session(session_factory) as session:
        stored = EvidenceRepository(session).add(original)

        assert stored == original
        assert stored.status.value == "unverified"


def test_evidence_transaction_rollback(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with (
        pytest.raises(RuntimeError, match="Simulated failure"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).add(original)

        raise RuntimeError("Simulated failure")

    with database_session(session_factory) as session:
        assert (
            EvidenceRepository(session).get(
                investigation.id,
                original.id,
            )
            is None
        )


def test_investigation_reconstructs_evidence_references(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with database_session(session_factory) as session:
        restored = InvestigationRepository(session).get(investigation.id)

        assert restored is not None
        assert restored.evidence_ids == (original.id,)


@pytest.mark.parametrize(
    "status",
    ["confirmed", "contradicted"],
)
def test_verify_evidence(
    session_factory,
    investigation,
    status,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with database_session(session_factory) as session:
        verified = EvidenceRepository(session).verify(
            investigation.id,
            original.id,
            status,
            "Test analyst",
            "Independently reviewed command output.",
        )

        assert verified.status.value == status
        assert verified.verified_by == "Test analyst"
        assert verified.verified_at is not None
        assert verified.verified_at.tzinfo == UTC
        assert verified.verified_at >= original.created_at

    with database_session(session_factory) as session:
        restored = EvidenceRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == verified


def test_verification_preserves_original_evidence(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        repository = EvidenceRepository(session)
        repository.add(original)

        verified = repository.verify(
            investigation.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Verified original output.",
        )

        assert verified.id == original.id
        assert verified.investigation_id == original.investigation_id
        assert verified.title == original.title
        assert verified.description == original.description
        assert verified.source == original.source
        assert verified.source_reference == original.source_reference
        assert verified.created_at == original.created_at


@pytest.mark.parametrize(
    "status",
    ["confirmed", "contradicted"],
)
def test_ai_evidence_verification_rejected(
    session_factory,
    investigation,
    status,
):
    original = make_evidence(
        investigation.id,
        source="ai_generated",
        source_reference="Demo AI provider",
    )

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with (
        pytest.raises(ValueError, match="AI-generated evidence"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            investigation.id,
            original.id,
            status,
            "Test analyst",
            "Attempted AI verification.",
        )


def test_reverification_rejected(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        repository = EvidenceRepository(session)
        repository.add(original)

        repository.verify(
            investigation.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Original verification.",
        )

    with (
        pytest.raises(ValueError, match="already been reviewed"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            investigation.id,
            original.id,
            "contradicted",
            "Another analyst",
            "Attempted replacement.",
        )


def test_invalid_verification_status_rejected(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with (
        pytest.raises(ValueError, match="Invalid evidence verification"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            investigation.id,
            original.id,
            "unverified",
            "Test analyst",
            "Invalid transition.",
        )


@pytest.mark.parametrize(
    "verifier,notes,message",
    [
        ("", "Valid notes", "Verifier identity"),
        ("   ", "Valid notes", "Verifier identity"),
        ("Test analyst", "", "Verification notes"),
        ("Test analyst", "   ", "Verification notes"),
    ],
)
def test_missing_verification_documentation_rejected(
    session_factory,
    investigation,
    verifier,
    notes,
    message,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with (
        pytest.raises(ValueError, match=message),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            investigation.id,
            original.id,
            "confirmed",
            verifier,
            notes,
        )


def test_cross_investigation_verification_rejected(
    session_factory,
    investigation,
):
    other = create_investigation(session_factory)
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with (
        pytest.raises(LookupError, match="Evidence not found"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            other.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Wrong investigation.",
        )


def test_missing_evidence_verification_rejected(
    session_factory,
    investigation,
):
    with (
        pytest.raises(LookupError, match="Evidence not found"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            investigation.id,
            uuid4(),
            "confirmed",
            "Test analyst",
            "Missing evidence.",
        )


def test_failed_verification_preserves_original(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with (
        pytest.raises(ValueError, match="Verification notes"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            investigation.id,
            original.id,
            "confirmed",
            "Test analyst",
            "",
        )

    with database_session(session_factory) as session:
        restored = EvidenceRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == original


def test_verification_transaction_rollback(
    session_factory,
    investigation,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    with (
        pytest.raises(RuntimeError, match="Simulated failure"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            investigation.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Temporary verification.",
        )

        raise RuntimeError("Simulated failure")

    with database_session(session_factory) as session:
        restored = EvidenceRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == original


def finalize_test_investigation(
    session_factory,
    investigation_id,
    status,
):
    from byzantine_resolve.db.models import (
        HypothesisRecord,
        InvestigationRecord,
    )

    now = datetime.now(UTC)
    hypothesis_id = uuid4()

    with database_session(session_factory) as session:
        hypothesis = HypothesisRecord(
            id=hypothesis_id,
            investigation_id=investigation_id,
            title="Test root cause",
            description="Root cause for finalized case testing.",
            status="confirmed",
            created_at=now,
            resolved_by="Test analyst",
            resolution_notes="Test resolution.",
            resolved_at=now,
        )

        session.add(hypothesis)
        session.flush()

        record = session.get(
            InvestigationRecord,
            investigation_id,
        )

        record.status = status
        record.root_cause_hypothesis_id = hypothesis_id
        record.resolution_summary = "Finalized case test."
        record.resolved_by = "Test analyst"
        record.resolved_at = now
        record.updated_at = now

        session.flush()


@pytest.mark.parametrize(
    "status",
    ["resolved", "closed"],
)
def test_add_evidence_to_finalized_case_rejected(
    session_factory,
    investigation,
    status,
):
    finalize_test_investigation(
        session_factory,
        investigation.id,
        status,
    )

    original = make_evidence(investigation.id)

    with (
        pytest.raises(ValueError, match="finalized investigation"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).add(original)


@pytest.mark.parametrize(
    "status",
    ["resolved", "closed"],
)
def test_verify_evidence_in_finalized_case_rejected(
    session_factory,
    investigation,
    status,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    finalize_test_investigation(
        session_factory,
        investigation.id,
        status,
    )

    with (
        pytest.raises(ValueError, match="finalized investigation"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            investigation.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Attempted verification after finalization.",
        )

    with database_session(session_factory) as session:
        restored = EvidenceRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == original


@pytest.mark.parametrize(
    "status",
    ["resolved", "closed"],
)
def test_finalized_case_evidence_remains_readable(
    session_factory,
    investigation,
    status,
):
    original = make_evidence(investigation.id)

    with database_session(session_factory) as session:
        EvidenceRepository(session).add(original)

    finalize_test_investigation(
        session_factory,
        investigation.id,
        status,
    )

    with database_session(session_factory) as session:
        repository = EvidenceRepository(session)

        assert (
            repository.get(
                investigation.id,
                original.id,
            )
            == original
        )

        assert repository.list_for_investigation(investigation.id) == (original,)


def test_missing_investigation_evidence_list_rejected(
    session_factory,
):
    with (
        pytest.raises(LookupError, match="Investigation not found"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).list_for_investigation(uuid4())


def test_missing_investigation_verification_rejected(
    session_factory,
):
    with (
        pytest.raises(LookupError, match="Investigation not found"),
        database_session(session_factory) as session,
    ):
        EvidenceRepository(session).verify(
            uuid4(),
            uuid4(),
            "confirmed",
            "Test analyst",
            "Missing investigation.",
        )
