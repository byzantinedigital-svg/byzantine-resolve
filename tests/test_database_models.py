"""Database model integrity and security tests."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.models import (
    Base,
    EvidenceAssociationRecord,
    EvidenceRecord,
    InvestigationRecord,
)
from byzantine_resolve.db.session import (
    create_session_factory,
    database_session,
)


@pytest.fixture(params=["metadata", "migration"])
def engine(request, tmp_path, monkeypatch):
    if request.param == "metadata":
        database_engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(database_engine)
    else:
        database_path = tmp_path / "security_test.db"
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


def make_investigation(**overrides):
    now = datetime.now(UTC)

    data = {
        "id": uuid4(),
        "title": "DNS connectivity investigation",
        "description": "User cannot resolve domain names.",
        "category": "it_support",
        "mode": "learning",
        "status": "open",
        "severity": "medium",
        "created_at": now,
        "updated_at": now,
    }

    data.update(overrides)

    return InvestigationRecord(**data)


def test_all_database_tables_exist(engine):
    assert set(inspect(engine).get_table_names()) - {"alembic_version"} == {
        "investigations",
        "evidence",
        "hypotheses",
        "evidence_associations",
        "scenario_sessions",
        "scenario_actions",
        "scenario_hypotheses",
    }


def test_valid_investigation_persists(session_factory):
    investigation = make_investigation()
    investigation_id = investigation.id

    with database_session(session_factory) as session:
        session.add(investigation)

    with database_session(session_factory) as session:
        stored = session.get(
            InvestigationRecord,
            investigation_id,
        )

        assert stored is not None
        assert stored.title == "DNS connectivity investigation"
        assert stored.status == "open"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("category", "invalid"),
        ("mode", "invalid"),
        ("status", "invalid"),
        ("severity", "invalid"),
        ("title", ""),
        ("title", "   "),
        ("title", "a" * 201),
        ("description", ""),
        ("description", "a" * 10001),
    ],
)
def test_invalid_investigation_rejected(session_factory, field, value):
    investigation = make_investigation(**{field: value})

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(investigation)
        session.flush()


@pytest.mark.parametrize("status", ["resolved", "closed"])
def test_resolution_requires_documentation(session_factory, status):
    investigation = make_investigation(status=status)

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(investigation)
        session.flush()


def test_duplicate_investigation_id_rejected(session_factory):
    investigation_id = uuid4()

    with database_session(session_factory) as session:
        session.add(make_investigation(id=investigation_id))

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(make_investigation(id=investigation_id))
        session.flush()


def make_evidence(investigation_id, **overrides):
    data = {
        "id": uuid4(),
        "investigation_id": investigation_id,
        "title": "DNS lookup output",
        "description": "DNS query returned a timeout.",
        "source": "command_output",
        "source_reference": "nslookup example.com",
        "status": "unverified",
        "created_at": datetime.now(UTC),
    }

    data.update(overrides)

    return EvidenceRecord(**data)


@pytest.fixture
def investigation_id(session_factory):
    investigation = make_investigation()

    with database_session(session_factory) as session:
        session.add(investigation)

    return investigation.id


def test_valid_evidence_persists(session_factory, investigation_id):
    evidence = make_evidence(investigation_id)

    with database_session(session_factory) as session:
        session.add(evidence)

    with database_session(session_factory) as session:
        stored = session.get(EvidenceRecord, evidence.id)

        assert stored is not None
        assert stored.investigation_id == investigation_id
        assert stored.status == "unverified"


def test_orphaned_evidence_rejected(session_factory):
    evidence = make_evidence(uuid4())

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(evidence)
        session.flush()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source", "invalid"),
        ("status", "invalid"),
        ("title", ""),
        ("title", "a" * 201),
        ("description", ""),
        ("description", "a" * 10001),
        ("source_reference", ""),
        ("source_reference", "a" * 501),
    ],
)
def test_invalid_evidence_rejected(session_factory, investigation_id, field, value):
    evidence = make_evidence(
        investigation_id,
        **{field: value},
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(evidence)
        session.flush()


@pytest.mark.parametrize("status", ["confirmed", "contradicted"])
def test_evidence_requires_verification_details(session_factory, investigation_id, status):
    evidence = make_evidence(
        investigation_id,
        status=status,
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(evidence)
        session.flush()


@pytest.mark.parametrize("status", ["confirmed", "contradicted"])
def test_ai_evidence_cannot_be_verified(session_factory, investigation_id, status):
    now = datetime.now(UTC)

    evidence = make_evidence(
        investigation_id,
        source="ai_generated",
        status=status,
        created_at=now,
        verified_by="Test analyst",
        verification_notes="Attempted verification.",
        verified_at=now,
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(evidence)
        session.flush()


@pytest.mark.parametrize("status", ["confirmed", "contradicted"])
def test_independent_evidence_can_be_verified(session_factory, investigation_id, status):
    now = datetime.now(UTC)

    evidence = make_evidence(
        investigation_id,
        status=status,
        created_at=now,
        verified_by="Test analyst",
        verification_notes="Independently reviewed output.",
        verified_at=now,
    )

    with database_session(session_factory) as session:
        session.add(evidence)

    with database_session(session_factory) as session:
        stored = session.get(EvidenceRecord, evidence.id)

        assert stored is not None
        assert stored.status == status
        assert stored.verified_by == "Test analyst"


def test_unverified_ai_evidence_allowed(session_factory, investigation_id):
    evidence = make_evidence(
        investigation_id,
        source="ai_generated",
    )

    with database_session(session_factory) as session:
        session.add(evidence)

    with database_session(session_factory) as session:
        stored = session.get(EvidenceRecord, evidence.id)

        assert stored is not None
        assert stored.source == "ai_generated"
        assert stored.status == "unverified"


def test_investigation_with_evidence_cannot_be_deleted(session_factory, investigation_id):
    with database_session(session_factory) as session:
        session.add(make_evidence(investigation_id))

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        investigation = session.get(
            InvestigationRecord,
            investigation_id,
        )

        session.delete(investigation)
        session.flush()


def make_hypothesis(investigation_id, **overrides):
    data = {
        "id": uuid4(),
        "investigation_id": investigation_id,
        "title": "Incorrect DNS configuration",
        "description": "The configured DNS server is unavailable.",
        "status": "proposed",
        "created_at": datetime.now(UTC),
    }

    data.update(overrides)

    return HypothesisRecord(**data)


def test_valid_hypothesis_persists(session_factory, investigation_id):
    hypothesis = make_hypothesis(investigation_id)

    with database_session(session_factory) as session:
        session.add(hypothesis)

    with database_session(session_factory) as session:
        stored = session.get(HypothesisRecord, hypothesis.id)

        assert stored is not None
        assert stored.status == "proposed"
        assert stored.investigation_id == investigation_id


def test_orphaned_hypothesis_rejected(session_factory):
    hypothesis = make_hypothesis(uuid4())

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(hypothesis)
        session.flush()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "invalid"),
        ("title", ""),
        ("title", "   "),
        ("title", "a" * 201),
        ("description", ""),
        ("description", "a" * 5001),
    ],
)
def test_invalid_hypothesis_rejected(session_factory, investigation_id, field, value):
    hypothesis = make_hypothesis(
        investigation_id,
        **{field: value},
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(hypothesis)
        session.flush()


@pytest.mark.parametrize("status", ["confirmed", "eliminated"])
def test_hypothesis_requires_resolution_details(session_factory, investigation_id, status):
    hypothesis = make_hypothesis(
        investigation_id,
        status=status,
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(hypothesis)
        session.flush()


def test_same_investigation_root_cause_allowed(session_factory, investigation_id):
    hypothesis = make_hypothesis(investigation_id)

    with database_session(session_factory) as session:
        session.add(hypothesis)

    with database_session(session_factory) as session:
        investigation = session.get(
            InvestigationRecord,
            investigation_id,
        )

        investigation.root_cause_hypothesis_id = hypothesis.id

    with database_session(session_factory) as session:
        investigation = session.get(
            InvestigationRecord,
            investigation_id,
        )

        assert investigation.root_cause_hypothesis_id == hypothesis.id


def test_nonexistent_root_cause_rejected(session_factory, investigation_id):
    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        investigation = session.get(
            InvestigationRecord,
            investigation_id,
        )

        investigation.root_cause_hypothesis_id = uuid4()
        session.flush()


def test_cross_investigation_root_cause_rejected(session_factory, investigation_id):
    other = make_investigation()

    with database_session(session_factory) as session:
        session.add(other)

    hypothesis = make_hypothesis(other.id)

    with database_session(session_factory) as session:
        session.add(hypothesis)

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        investigation = session.get(
            InvestigationRecord,
            investigation_id,
        )

        investigation.root_cause_hypothesis_id = hypothesis.id
        session.flush()


def test_referenced_root_cause_cannot_be_deleted(session_factory, investigation_id):
    hypothesis = make_hypothesis(investigation_id)

    with database_session(session_factory) as session:
        session.add(hypothesis)

    with database_session(session_factory) as session:
        investigation = session.get(
            InvestigationRecord,
            investigation_id,
        )

        investigation.root_cause_hypothesis_id = hypothesis.id

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        stored = session.get(HypothesisRecord, hypothesis.id)

        session.delete(stored)
        session.flush()


def test_investigation_with_hypothesis_cannot_be_deleted(session_factory, investigation_id):
    with database_session(session_factory) as session:
        session.add(make_hypothesis(investigation_id))

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        investigation = session.get(
            InvestigationRecord,
            investigation_id,
        )

        session.delete(investigation)
        session.flush()


from byzantine_resolve.db.models import HypothesisRecord


@pytest.fixture
def confirmed_evidence(session_factory, investigation_id):
    now = datetime.now(UTC)

    evidence = make_evidence(
        investigation_id,
        status="confirmed",
        created_at=now,
        verified_by="Test analyst",
        verification_notes="Independently verified.",
        verified_at=now,
    )

    with database_session(session_factory) as session:
        session.add(evidence)

    return evidence


@pytest.fixture
def hypothesis(session_factory, investigation_id):
    record = make_hypothesis(investigation_id)

    with database_session(session_factory) as session:
        session.add(record)

    return record


def make_association(
    investigation_id,
    hypothesis_id,
    evidence_id,
    **overrides,
):
    data = {
        "investigation_id": investigation_id,
        "hypothesis_id": hypothesis_id,
        "evidence_id": evidence_id,
        "relationship": "supporting",
        "evidence_status": "confirmed",
    }

    data.update(overrides)

    return EvidenceAssociationRecord(**data)


@pytest.mark.parametrize("relationship", ["supporting", "contradicting"])
def test_valid_evidence_association(
    session_factory,
    investigation_id,
    confirmed_evidence,
    hypothesis,
    relationship,
):
    association = make_association(
        investigation_id,
        hypothesis.id,
        confirmed_evidence.id,
        relationship=relationship,
    )

    with database_session(session_factory) as session:
        session.add(association)

    with database_session(session_factory) as session:
        stored = session.get(
            EvidenceAssociationRecord,
            (hypothesis.id, confirmed_evidence.id),
        )

        assert stored is not None
        assert stored.relationship == relationship


@pytest.mark.parametrize(
    ("source", "status"),
    [
        ("command_output", "unverified"),
        ("command_output", "contradicted"),
        ("ai_generated", "unverified"),
    ],
)
def test_ineligible_evidence_association_rejected(
    session_factory,
    investigation_id,
    hypothesis,
    source,
    status,
):
    now = datetime.now(UTC)

    evidence = make_evidence(
        investigation_id,
        source=source,
        status=status,
        created_at=now,
    )

    if status == "contradicted":
        evidence.verified_by = "Test analyst"
        evidence.verification_notes = "Evidence contradicted."
        evidence.verified_at = now

    with database_session(session_factory) as session:
        session.add(evidence)

    association = make_association(
        investigation_id,
        hypothesis.id,
        evidence.id,
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(association)
        session.flush()


def test_evidence_status_bypass_rejected(
    session_factory,
    investigation_id,
    hypothesis,
):
    evidence = make_evidence(investigation_id)

    with database_session(session_factory) as session:
        session.add(evidence)

    association = make_association(
        investigation_id,
        hypothesis.id,
        evidence.id,
        evidence_status="unverified",
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(association)
        session.flush()


def test_cross_investigation_evidence_rejected(
    session_factory,
    investigation_id,
    hypothesis,
):
    other = make_investigation()

    with database_session(session_factory) as session:
        session.add(other)

    now = datetime.now(UTC)

    evidence = make_evidence(
        other.id,
        status="confirmed",
        created_at=now,
        verified_by="Test analyst",
        verification_notes="Independently verified.",
        verified_at=now,
    )

    with database_session(session_factory) as session:
        session.add(evidence)

    association = make_association(
        investigation_id,
        hypothesis.id,
        evidence.id,
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(association)
        session.flush()


def test_cross_investigation_hypothesis_rejected(
    session_factory,
    investigation_id,
    confirmed_evidence,
):
    other = make_investigation()

    with database_session(session_factory) as session:
        session.add(other)

    other_hypothesis = make_hypothesis(other.id)

    with database_session(session_factory) as session:
        session.add(other_hypothesis)

    association = make_association(
        investigation_id,
        other_hypothesis.id,
        confirmed_evidence.id,
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(association)
        session.flush()


def test_duplicate_association_rejected(
    session_factory,
    investigation_id,
    confirmed_evidence,
    hypothesis,
):
    with database_session(session_factory) as session:
        session.add(
            make_association(
                investigation_id,
                hypothesis.id,
                confirmed_evidence.id,
            )
        )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(
            make_association(
                investigation_id,
                hypothesis.id,
                confirmed_evidence.id,
                relationship="contradicting",
            )
        )
        session.flush()


def test_invalid_relationship_rejected(
    session_factory,
    investigation_id,
    confirmed_evidence,
    hypothesis,
):
    association = make_association(
        investigation_id,
        hypothesis.id,
        confirmed_evidence.id,
        relationship="invalid",
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(association)
        session.flush()


@pytest.mark.parametrize("missing_record", ["evidence", "hypothesis"])
def test_nonexistent_association_record_rejected(
    session_factory,
    investigation_id,
    confirmed_evidence,
    hypothesis,
    missing_record,
):
    evidence_id = confirmed_evidence.id
    hypothesis_id = hypothesis.id

    if missing_record == "evidence":
        evidence_id = uuid4()
    else:
        hypothesis_id = uuid4()

    association = make_association(
        investigation_id,
        hypothesis_id,
        evidence_id,
    )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        session.add(association)
        session.flush()


def test_associated_evidence_cannot_be_downgraded(
    session_factory,
    investigation_id,
    confirmed_evidence,
    hypothesis,
):
    with database_session(session_factory) as session:
        session.add(
            make_association(
                investigation_id,
                hypothesis.id,
                confirmed_evidence.id,
            )
        )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        stored = session.get(
            EvidenceRecord,
            confirmed_evidence.id,
        )

        stored.status = "unverified"
        session.flush()


def test_associated_evidence_cannot_be_deleted(
    session_factory,
    investigation_id,
    confirmed_evidence,
    hypothesis,
):
    with database_session(session_factory) as session:
        session.add(
            make_association(
                investigation_id,
                hypothesis.id,
                confirmed_evidence.id,
            )
        )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        stored = session.get(
            EvidenceRecord,
            confirmed_evidence.id,
        )

        session.delete(stored)
        session.flush()


def test_associated_hypothesis_cannot_be_deleted(
    session_factory,
    investigation_id,
    confirmed_evidence,
    hypothesis,
):
    with database_session(session_factory) as session:
        session.add(
            make_association(
                investigation_id,
                hypothesis.id,
                confirmed_evidence.id,
            )
        )

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        stored = session.get(
            HypothesisRecord,
            hypothesis.id,
        )

        session.delete(stored)
        session.flush()
