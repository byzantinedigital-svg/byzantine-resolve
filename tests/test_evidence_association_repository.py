"""Automated evidence association repository tests."""

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config

from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.models import Base
from byzantine_resolve.db.session import (
    create_session_factory,
    database_session,
)
from byzantine_resolve.models.evidence import Evidence
from byzantine_resolve.models.hypothesis import Hypothesis
from byzantine_resolve.models.investigation import Investigation
from byzantine_resolve.repositories.evidence_association_repository import (
    EvidenceAssociationRepository,
)
from byzantine_resolve.repositories.evidence_repository import (
    EvidenceRepository,
)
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
        database_path = tmp_path / "association_repository.db"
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


def create_hypothesis(session, investigation_id):
    return HypothesisRepository(session).add(
        Hypothesis(
            investigation_id=investigation_id,
            title="Incorrect DNS configuration",
            description="The workstation uses an incorrect DNS server.",
        )
    )


def create_evidence(
    session,
    investigation_id,
    status="confirmed",
    source="command_output",
):
    repository = EvidenceRepository(session)

    evidence = repository.add(
        Evidence(
            investigation_id=investigation_id,
            title="Diagnostic evidence",
            description="Diagnostic output collected during investigation.",
            source=source,
            source_reference="Test diagnostic source",
        )
    )

    if status != "unverified":
        evidence = repository.verify(
            investigation_id,
            evidence.id,
            status,
            "Test analyst",
            "Reviewed diagnostic evidence.",
        )

    return evidence


@pytest.mark.parametrize(
    "supports,expected",
    [
        (True, "supported"),
        (False, "under_investigation"),
    ],
)
def test_associate_confirmed_evidence(
    session_factory,
    investigation,
    supports,
    expected,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
        )

        updated = EvidenceAssociationRepository(session).associate(
            investigation.id,
            hypothesis.id,
            evidence.id,
            supports,
        )

        assert updated.status.value == expected

        if supports:
            assert updated.supporting_evidence_ids == (evidence.id,)
            assert updated.contradicting_evidence_ids == ()
        else:
            assert updated.contradicting_evidence_ids == (evidence.id,)
            assert updated.supporting_evidence_ids == ()

    with database_session(session_factory) as session:
        restored = HypothesisRepository(session).get(
            investigation.id,
            hypothesis.id,
        )

        assert restored == updated


def test_conflicting_evidence_updates_status(
    session_factory,
    investigation,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        supporting = create_evidence(
            session,
            investigation.id,
        )

        contradicting = create_evidence(
            session,
            investigation.id,
        )

        repository = EvidenceAssociationRepository(session)

        supported = repository.associate(
            investigation.id,
            hypothesis.id,
            supporting.id,
            True,
        )

        assert supported.status.value == "supported"

        updated = repository.associate(
            investigation.id,
            hypothesis.id,
            contradicting.id,
            False,
        )

        assert updated.status.value == "under_investigation"
        assert updated.supporting_evidence_ids == (supporting.id,)
        assert updated.contradicting_evidence_ids == (contradicting.id,)


@pytest.mark.parametrize(
    "status",
    ["unverified", "contradicted"],
)
def test_unconfirmed_evidence_rejected(
    session_factory,
    investigation,
    status,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
            status=status,
        )

        with pytest.raises(
            ValueError,
            match="Only confirmed evidence",
        ):
            EvidenceAssociationRepository(session).associate(
                investigation.id,
                hypothesis.id,
                evidence.id,
                True,
            )


def test_ai_evidence_association_rejected(
    session_factory,
    investigation,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
            status="unverified",
            source="ai_generated",
        )

        with pytest.raises(
            ValueError,
            match="AI-generated evidence",
        ):
            EvidenceAssociationRepository(session).associate(
                investigation.id,
                hypothesis.id,
                evidence.id,
                True,
            )


@pytest.mark.parametrize(
    "supports",
    [True, False],
)
def test_duplicate_association_rejected(
    session_factory,
    investigation,
    supports,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
        )

        repository = EvidenceAssociationRepository(session)

        repository.associate(
            investigation.id,
            hypothesis.id,
            evidence.id,
            True,
        )

        with pytest.raises(
            ValueError,
            match="already associated",
        ):
            repository.associate(
                investigation.id,
                hypothesis.id,
                evidence.id,
                supports,
            )


@pytest.mark.parametrize(
    "supports",
    [1, 0, "true", None],
)
def test_nonboolean_association_rejected(
    session_factory,
    investigation,
    supports,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
        )

        with pytest.raises(
            TypeError,
            match="requires a boolean decision",
        ):
            EvidenceAssociationRepository(session).associate(
                investigation.id,
                hypothesis.id,
                evidence.id,
                supports,
            )


def test_missing_investigation_rejected(session_factory):
    with (
        database_session(session_factory) as session,
        pytest.raises(
            LookupError,
            match="Investigation not found",
        ),
    ):
        EvidenceAssociationRepository(session).associate(
            uuid4(),
            uuid4(),
            uuid4(),
            True,
        )


@pytest.mark.parametrize(
    "missing_record",
    ["hypothesis", "evidence"],
)
def test_missing_association_record_rejected(
    session_factory,
    investigation,
    missing_record,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
        )

        hypothesis_id = uuid4() if missing_record == "hypothesis" else hypothesis.id

        evidence_id = uuid4() if missing_record == "evidence" else evidence.id

        with pytest.raises(
            LookupError,
            match="not found in this investigation",
        ):
            EvidenceAssociationRepository(session).associate(
                investigation.id,
                hypothesis_id,
                evidence_id,
                True,
            )


@pytest.mark.parametrize(
    "foreign_record",
    ["hypothesis", "evidence"],
)
def test_cross_investigation_association_rejected(
    session_factory,
    investigation,
    foreign_record,
):
    other = create_investigation(session_factory)

    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            other.id if foreign_record == "hypothesis" else investigation.id,
        )

        evidence = create_evidence(
            session,
            other.id if foreign_record == "evidence" else investigation.id,
        )

        with pytest.raises(
            LookupError,
            match="not found in this investigation",
        ):
            EvidenceAssociationRepository(session).associate(
                investigation.id,
                hypothesis.id,
                evidence.id,
                True,
            )


@pytest.mark.parametrize(
    "status,supports",
    [
        ("confirmed", True),
        ("eliminated", False),
    ],
)
def test_finalized_hypothesis_association_rejected(
    session_factory,
    investigation,
    status,
    supports,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        original_evidence = create_evidence(
            session,
            investigation.id,
        )

        repository = EvidenceAssociationRepository(session)

        repository.associate(
            investigation.id,
            hypothesis.id,
            original_evidence.id,
            supports,
        )

        HypothesisRepository(session).resolve(
            investigation.id,
            hypothesis.id,
            status,
            "Test analyst",
            "Evidence reviewed and hypothesis finalized.",
        )

        additional_evidence = create_evidence(
            session,
            investigation.id,
        )

        with pytest.raises(
            ValueError,
            match="Finalized hypotheses",
        ):
            repository.associate(
                investigation.id,
                hypothesis.id,
                additional_evidence.id,
                True,
            )


@pytest.mark.parametrize(
    "status",
    ["resolved", "closed"],
)
def test_finalized_investigation_association_rejected(
    session_factory,
    investigation,
    status,
):
    from datetime import UTC, datetime

    from byzantine_resolve.db.models import InvestigationRecord

    with database_session(session_factory) as session:
        root_cause = create_hypothesis(
            session,
            investigation.id,
        )

        pending_hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
        )

        repository = EvidenceAssociationRepository(session)

        repository.associate(
            investigation.id,
            root_cause.id,
            evidence.id,
            True,
        )

        HypothesisRepository(session).resolve(
            investigation.id,
            root_cause.id,
            "confirmed",
            "Test analyst",
            "Root cause independently confirmed.",
        )

        record = session.get(
            InvestigationRecord,
            investigation.id,
        )

        now = datetime.now(UTC)

        record.status = status
        record.root_cause_hypothesis_id = root_cause.id
        record.resolution_summary = "Investigation completed."
        record.resolved_by = "Test analyst"
        record.resolved_at = now
        record.updated_at = now

        session.flush()

        with pytest.raises(
            ValueError,
            match="finalized investigation",
        ):
            repository.associate(
                investigation.id,
                pending_hypothesis.id,
                evidence.id,
                True,
            )


def test_association_transaction_rollback(
    session_factory,
    investigation,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
        )

    with (
        pytest.raises(RuntimeError, match="Simulated failure"),
        database_session(session_factory) as session,
    ):
        updated = EvidenceAssociationRepository(session).associate(
            investigation.id,
            hypothesis.id,
            evidence.id,
            True,
        )

        assert updated.status.value == "supported"

        raise RuntimeError("Simulated failure")

    with database_session(session_factory) as session:
        restored = HypothesisRepository(session).get(
            investigation.id,
            hypothesis.id,
        )

        assert restored == hypothesis
        assert restored.supporting_evidence_ids == ()
        assert restored.contradicting_evidence_ids == ()
        assert restored.status.value == "proposed"


def test_same_evidence_can_inform_multiple_hypotheses(
    session_factory,
    investigation,
):
    with database_session(session_factory) as session:
        first = create_hypothesis(
            session,
            investigation.id,
        )

        second = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
        )

        repository = EvidenceAssociationRepository(session)

        supported = repository.associate(
            investigation.id,
            first.id,
            evidence.id,
            True,
        )

        contradicted = repository.associate(
            investigation.id,
            second.id,
            evidence.id,
            False,
        )

        assert supported.supporting_evidence_ids == (evidence.id,)

        assert contradicted.contradicting_evidence_ids == (evidence.id,)

        assert supported.status.value == "supported"
        assert contradicted.status.value == "under_investigation"


def test_association_preserves_evidence_provenance(
    session_factory,
    investigation,
):
    with database_session(session_factory) as session:
        hypothesis = create_hypothesis(
            session,
            investigation.id,
        )

        evidence = create_evidence(
            session,
            investigation.id,
        )

        EvidenceAssociationRepository(session).associate(
            investigation.id,
            hypothesis.id,
            evidence.id,
            True,
        )

    with database_session(session_factory) as session:
        restored = EvidenceRepository(session).get(
            investigation.id,
            evidence.id,
        )

        assert restored == evidence
