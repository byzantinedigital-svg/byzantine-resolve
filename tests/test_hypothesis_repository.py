"""Automated hypothesis repository persistence tests."""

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
from byzantine_resolve.models.hypothesis import Hypothesis
from byzantine_resolve.models.investigation import Investigation
from byzantine_resolve.repositories.hypothesis_repository import (
    HypothesisRepository,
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
        database_path = tmp_path / "hypothesis_repository.db"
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


def make_hypothesis(investigation_id, **overrides):
    values = {
        "investigation_id": investigation_id,
        "title": "Incorrect DNS configuration",
        "description": "The workstation uses an incorrect DNS server.",
    }

    values.update(overrides)

    return Hypothesis(**values)


def test_add_hypothesis(session_factory, investigation):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        stored = HypothesisRepository(session).add(original)

        assert stored == original
        assert stored.status.value == "proposed"


def test_retrieve_hypothesis_from_new_session(
    session_factory,
    investigation,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    with database_session(session_factory) as session:
        restored = HypothesisRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == original
        assert restored.created_at.tzinfo == UTC


def test_missing_hypothesis_returns_none(
    session_factory,
    investigation,
):
    with database_session(session_factory) as session:
        assert (
            HypothesisRepository(session).get(
                investigation.id,
                uuid4(),
            )
            is None
        )


def test_cross_investigation_hypothesis_isolation(
    session_factory,
    investigation,
):
    other = create_investigation(session_factory)
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)

        assert repository.get(other.id, original.id) is None
        assert repository.list_for_investigation(other.id) == ()
        assert (
            repository.get(
                investigation.id,
                original.id,
            )
            == original
        )


def test_empty_hypothesis_list(
    session_factory,
    investigation,
):
    with database_session(session_factory) as session:
        assert HypothesisRepository(session).list_for_investigation(investigation.id) == ()


def test_hypothesis_list_creation_order(
    session_factory,
    investigation,
):
    now = datetime.now(UTC)

    first = make_hypothesis(
        investigation.id,
        title="First hypothesis",
        created_at=now,
    )

    second = make_hypothesis(
        investigation.id,
        title="Second hypothesis",
        created_at=now + timedelta(seconds=1),
    )

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)

        repository.add(second)
        repository.add(first)

    with database_session(session_factory) as session:
        assert HypothesisRepository(session).list_for_investigation(investigation.id) == (
            first,
            second,
        )


def test_orphan_hypothesis_rejected(session_factory):
    original = make_hypothesis(uuid4())

    with (
        pytest.raises(LookupError, match="Investigation not found"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).add(original)


def test_duplicate_hypothesis_rejected(
    session_factory,
    investigation,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).add(original)


def test_nonproposed_hypothesis_rejected(
    session_factory,
    investigation,
):
    original = make_hypothesis(
        investigation.id,
        status="under_investigation",
    )

    with (
        pytest.raises(ValueError, match="must be proposed"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).add(original)


@pytest.mark.parametrize(
    "field",
    ["supporting_evidence_ids", "contradicting_evidence_ids"],
)
def test_preassociated_hypothesis_rejected(
    session_factory,
    investigation,
    field,
):
    original = make_hypothesis(
        investigation.id,
        **{field: (uuid4(),)},
    )

    with (
        pytest.raises(ValueError, match="evidence references"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).add(original)


def test_preresolved_hypothesis_rejected(
    session_factory,
    investigation,
):
    original = make_hypothesis(
        investigation.id,
        resolved_by="Test analyst",
    )

    with (
        pytest.raises(ValueError, match="resolution details"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).add(original)


def test_hypothesis_transaction_rollback(
    session_factory,
    investigation,
):
    original = make_hypothesis(investigation.id)

    with (
        pytest.raises(RuntimeError, match="Simulated failure"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).add(original)

        raise RuntimeError("Simulated failure")

    with database_session(session_factory) as session:
        assert (
            HypothesisRepository(session).get(
                investigation.id,
                original.id,
            )
            is None
        )


def test_investigation_reconstructs_hypothesis_references(
    session_factory,
    investigation,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    with database_session(session_factory) as session:
        restored = InvestigationRepository(session).get(investigation.id)

        assert restored is not None
        assert restored.hypothesis_ids == (original.id,)


def test_missing_investigation_hypothesis_list_rejected(
    session_factory,
):
    with (
        pytest.raises(LookupError, match="Investigation not found"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).list_for_investigation(uuid4())


def attach_test_evidence(
    session,
    investigation_id,
    hypothesis_id,
    relationship,
):
    from byzantine_resolve.db.models import EvidenceAssociationRecord
    from byzantine_resolve.models.evidence import Evidence
    from byzantine_resolve.repositories.evidence_repository import (
        EvidenceRepository,
    )

    evidence = Evidence(
        investigation_id=investigation_id,
        title="Independent diagnostic evidence",
        description="Diagnostic output reviewed by analyst.",
        source="command_output",
        source_reference="Test diagnostic command",
    )

    repository = EvidenceRepository(session)
    repository.add(evidence)

    repository.verify(
        investigation_id,
        evidence.id,
        "confirmed",
        "Test analyst",
        "Independently verified output.",
    )

    association = EvidenceAssociationRecord(
        investigation_id=investigation_id,
        hypothesis_id=hypothesis_id,
        evidence_id=evidence.id,
        relationship=relationship,
        evidence_status="confirmed",
    )

    session.add(association)
    session.flush()

    return evidence.id


@pytest.mark.parametrize(
    "relationships,expected",
    [
        ((), "proposed"),
        (("supporting",), "supported"),
        (("contradicting",), "under_investigation"),
        (
            ("supporting", "contradicting"),
            "under_investigation",
        ),
    ],
)
def test_refresh_hypothesis_status(
    session_factory,
    investigation,
    relationships,
    expected,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)
        repository.add(original)

        for relationship in relationships:
            attach_test_evidence(
                session,
                investigation.id,
                original.id,
                relationship,
            )

        updated = repository.refresh_status(
            investigation.id,
            original.id,
        )

        assert updated.status.value == expected

    with database_session(session_factory) as session:
        restored = HypothesisRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == updated


@pytest.mark.parametrize(
    "relationship,status",
    [
        ("supporting", "confirmed"),
        ("contradicting", "eliminated"),
    ],
)
def test_resolve_hypothesis(
    session_factory,
    investigation,
    relationship,
    status,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)
        repository.add(original)

        evidence_id = attach_test_evidence(
            session,
            investigation.id,
            original.id,
            relationship,
        )

        repository.refresh_status(
            investigation.id,
            original.id,
        )

        resolved = repository.resolve(
            investigation.id,
            original.id,
            status,
            "Test analyst",
            "Reviewed independently confirmed evidence.",
        )

        assert resolved.status.value == status
        assert resolved.resolved_by == "Test analyst"
        assert resolved.resolved_at is not None
        assert resolved.resolved_at.tzinfo == UTC
        assert resolved.id == original.id
        assert resolved.title == original.title
        assert resolved.description == original.description
        assert resolved.created_at == original.created_at

        if relationship == "supporting":
            assert resolved.supporting_evidence_ids == (evidence_id,)
        else:
            assert resolved.contradicting_evidence_ids == (evidence_id,)

    with database_session(session_factory) as session:
        restored = HypothesisRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == resolved


@pytest.mark.parametrize(
    "status,message",
    [
        ("confirmed", "Confirmation requires supporting evidence"),
        ("eliminated", "Elimination requires contradicting evidence"),
    ],
)
def test_unsupported_resolution_rejected(
    session_factory,
    investigation,
    status,
    message,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    with (
        pytest.raises(ValueError, match=message),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).resolve(
            investigation.id,
            original.id,
            status,
            "Test analyst",
            "Unsupported conclusion.",
        )


@pytest.mark.parametrize(
    "resolver,notes,message",
    [
        ("", "Valid notes", "Resolver identity"),
        ("   ", "Valid notes", "Resolver identity"),
        ("Test analyst", "", "Resolution notes"),
        ("Test analyst", "   ", "Resolution notes"),
    ],
)
def test_missing_resolution_documentation_rejected(
    session_factory,
    investigation,
    resolver,
    notes,
    message,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)
        repository.add(original)

        attach_test_evidence(
            session,
            investigation.id,
            original.id,
            "supporting",
        )

    with (
        pytest.raises(ValueError, match=message),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).resolve(
            investigation.id,
            original.id,
            "confirmed",
            resolver,
            notes,
        )


def test_invalid_resolution_status_rejected(
    session_factory,
    investigation,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    with (
        pytest.raises(ValueError, match="Invalid hypothesis resolution"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).resolve(
            investigation.id,
            original.id,
            "proposed",
            "Test analyst",
            "Invalid resolution.",
        )


@pytest.mark.parametrize(
    "operation",
    ["refresh", "resolve"],
)
def test_finalized_hypothesis_modification_rejected(
    session_factory,
    investigation,
    operation,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)
        repository.add(original)

        attach_test_evidence(
            session,
            investigation.id,
            original.id,
            "supporting",
        )

        repository.resolve(
            investigation.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Original resolution.",
        )

    with (
        pytest.raises(ValueError, match="Finalized hypotheses"),
        database_session(session_factory) as session,
    ):
        repository = HypothesisRepository(session)

        if operation == "refresh":
            repository.refresh_status(
                investigation.id,
                original.id,
            )
        else:
            repository.resolve(
                investigation.id,
                original.id,
                "eliminated",
                "Another analyst",
                "Attempted replacement.",
            )


def test_cross_investigation_resolution_rejected(
    session_factory,
    investigation,
):
    other = create_investigation(session_factory)
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    with (
        pytest.raises(LookupError, match="Hypothesis not found"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).resolve(
            other.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Wrong investigation.",
        )


def test_resolution_transaction_rollback(
    session_factory,
    investigation,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)
        repository.add(original)

        attach_test_evidence(
            session,
            investigation.id,
            original.id,
            "supporting",
        )

        before = repository.refresh_status(
            investigation.id,
            original.id,
        )

    with (
        pytest.raises(RuntimeError, match="Simulated failure"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).resolve(
            investigation.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Temporary resolution.",
        )

        raise RuntimeError("Simulated failure")

    with database_session(session_factory) as session:
        restored = HypothesisRepository(session).get(
            investigation.id,
            original.id,
        )

        assert restored == before


def finalize_hypothesis_test_case(
    session_factory,
    investigation_id,
    status,
):
    from byzantine_resolve.db.models import InvestigationRecord

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)

        root_cause = repository.add(make_hypothesis(investigation_id))

        attach_test_evidence(
            session,
            investigation_id,
            root_cause.id,
            "supporting",
        )

        repository.resolve(
            investigation_id,
            root_cause.id,
            "confirmed",
            "Test analyst",
            "Confirmed root cause.",
        )

        record = session.get(
            InvestigationRecord,
            investigation_id,
        )

        now = datetime.now(UTC)

        record.status = status
        record.root_cause_hypothesis_id = root_cause.id
        record.resolution_summary = "Investigation completed."
        record.resolved_by = "Test analyst"
        record.resolved_at = now
        record.updated_at = now

        session.flush()


@pytest.mark.parametrize(
    "status",
    ["resolved", "closed"],
)
def test_add_hypothesis_to_finalized_case_rejected(
    session_factory,
    investigation,
    status,
):
    finalize_hypothesis_test_case(
        session_factory,
        investigation.id,
        status,
    )

    original = make_hypothesis(investigation.id)

    with (
        pytest.raises(ValueError, match="finalized investigation"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).add(original)


@pytest.mark.parametrize(
    "status",
    ["resolved", "closed"],
)
def test_refresh_hypothesis_in_finalized_case_rejected(
    session_factory,
    investigation,
    status,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    finalize_hypothesis_test_case(
        session_factory,
        investigation.id,
        status,
    )

    with (
        pytest.raises(ValueError, match="finalized investigation"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).refresh_status(
            investigation.id,
            original.id,
        )


@pytest.mark.parametrize(
    "status",
    ["resolved", "closed"],
)
def test_resolve_hypothesis_in_finalized_case_rejected(
    session_factory,
    investigation,
    status,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

        attach_test_evidence(
            session,
            investigation.id,
            original.id,
            "supporting",
        )

    finalize_hypothesis_test_case(
        session_factory,
        investigation.id,
        status,
    )

    with (
        pytest.raises(ValueError, match="finalized investigation"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).resolve(
            investigation.id,
            original.id,
            "confirmed",
            "Test analyst",
            "Attempted resolution after case finalization.",
        )


@pytest.mark.parametrize(
    "status",
    ["resolved", "closed"],
)
def test_finalized_case_hypotheses_remain_readable(
    session_factory,
    investigation,
    status,
):
    original = make_hypothesis(investigation.id)

    with database_session(session_factory) as session:
        HypothesisRepository(session).add(original)

    finalize_hypothesis_test_case(
        session_factory,
        investigation.id,
        status,
    )

    with database_session(session_factory) as session:
        repository = HypothesisRepository(session)

        assert (
            repository.get(
                investigation.id,
                original.id,
            )
            == original
        )

        assert original in repository.list_for_investigation(investigation.id)


def test_missing_hypothesis_refresh_rejected(
    session_factory,
    investigation,
):
    with (
        pytest.raises(LookupError, match="Hypothesis not found"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).refresh_status(
            investigation.id,
            uuid4(),
        )


def test_missing_investigation_resolution_rejected(
    session_factory,
):
    with (
        pytest.raises(LookupError, match="Investigation not found"),
        database_session(session_factory) as session,
    ):
        HypothesisRepository(session).resolve(
            uuid4(),
            uuid4(),
            "confirmed",
            "Test analyst",
            "Missing investigation.",
        )
