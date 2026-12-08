"""Automated investigation repository persistence tests."""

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
from byzantine_resolve.models.enums import InvestigationCategory
from byzantine_resolve.models.investigation import Investigation
from byzantine_resolve.repositories.investigation_repository import (
    InvestigationRepository,
)


@pytest.fixture(params=["metadata", "migration"])
def engine(request, tmp_path, monkeypatch):
    if request.param == "metadata":
        database_engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(database_engine)
    else:
        database_path = tmp_path / "repository_migration.db"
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
    values = {
        "title": "DNS troubleshooting",
        "description": "User cannot resolve domain names.",
        "category": InvestigationCategory.IT_SUPPORT,
    }

    values.update(overrides)

    return Investigation(**values)


def test_add_investigation(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        repository = InvestigationRepository(session)
        stored = repository.add(original)

        assert stored == original


def test_get_investigation_from_new_session(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    with database_session(session_factory) as session:
        restored = InvestigationRepository(session).get(original.id)

        assert restored == original
        assert restored.created_at.tzinfo == UTC
        assert restored.updated_at.tzinfo == UTC


def test_get_missing_investigation(session_factory):
    with database_session(session_factory) as session:
        repository = InvestigationRepository(session)

        assert repository.get(uuid4()) is None


def test_list_empty_repository(session_factory):
    with database_session(session_factory) as session:
        repository = InvestigationRepository(session)

        assert repository.list_all() == ()


def test_list_investigations_in_creation_order(session_factory):
    now = datetime.now(UTC)

    first = make_investigation(
        title="First investigation",
        created_at=now,
        updated_at=now,
    )

    second = make_investigation(
        title="Second investigation",
        created_at=now + timedelta(seconds=1),
        updated_at=now + timedelta(seconds=1),
    )

    with database_session(session_factory) as session:
        repository = InvestigationRepository(session)

        repository.add(second)
        repository.add(first)

    with database_session(session_factory) as session:
        repository = InvestigationRepository(session)

        assert repository.list_all() == (first, second)


def test_duplicate_investigation_rejected(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    with (
        pytest.raises(IntegrityError),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).add(original)


def test_new_investigation_rejects_existing_references(
    session_factory,
):
    original = make_investigation(
        evidence_ids=(uuid4(),),
    )

    with (
        pytest.raises(ValueError, match="existing record references"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).add(original)


def test_investigation_transaction_rollback(session_factory):
    original = make_investigation()

    with (
        pytest.raises(RuntimeError, match="Simulated failure"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).add(original)

        raise RuntimeError("Simulated failure")

    with database_session(session_factory) as session:
        repository = InvestigationRepository(session)

        assert repository.get(original.id) is None


def test_investigation_survives_database_reopening(tmp_path):
    database_path = tmp_path / "repository_test.db"
    database_url = f"sqlite:///{database_path.as_posix()}"

    original = make_investigation()

    first_engine = create_database_engine(database_url)

    try:
        Base.metadata.create_all(first_engine)
        factory = create_session_factory(first_engine)

        with database_session(factory) as session:
            InvestigationRepository(session).add(original)
    finally:
        first_engine.dispose()

    second_engine = create_database_engine(database_url)

    try:
        factory = create_session_factory(second_engine)

        with database_session(factory) as session:
            restored = InvestigationRepository(session).get(original.id)

            assert restored == original
    finally:
        second_engine.dispose()


def test_update_investigation(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    data = original.model_dump()
    data["title"] = "Updated DNS investigation"
    data["status"] = "in_progress"
    data["severity"] = "high"
    data["updated_at"] = original.updated_at + timedelta(seconds=1)

    updated = Investigation.model_validate(data)

    with database_session(session_factory) as session:
        result = InvestigationRepository(session).update(updated)

        assert result == updated

    with database_session(session_factory) as session:
        restored = InvestigationRepository(session).get(original.id)

        assert restored == updated
        assert restored.created_at == original.created_at


def test_update_missing_investigation_rejected(session_factory):
    original = make_investigation()

    with (
        pytest.raises(LookupError, match="Investigation not found"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).update(original)


def test_update_creation_timestamp_rejected(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    data = original.model_dump()
    data["created_at"] = original.created_at - timedelta(seconds=1)

    updated = Investigation.model_validate(data)

    with (
        pytest.raises(ValueError, match="creation timestamp"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).update(updated)


def test_backward_update_timestamp_rejected(session_factory):
    now = datetime.now(UTC)

    original = make_investigation(
        created_at=now,
        updated_at=now + timedelta(seconds=10),
    )

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    data = original.model_dump()
    data["updated_at"] = now + timedelta(seconds=5)

    updated = Investigation.model_validate(data)

    with (
        pytest.raises(ValueError, match="cannot move backward"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).update(updated)


def test_update_invalid_evidence_references_rejected(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    data = original.model_dump()
    data["evidence_ids"] = (uuid4(),)

    updated = Investigation.model_validate(data)

    with (
        pytest.raises(ValueError, match="Evidence references"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).update(updated)


def test_update_invalid_hypothesis_references_rejected(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    data = original.model_dump()
    data["hypothesis_ids"] = (uuid4(),)

    updated = Investigation.model_validate(data)

    with (
        pytest.raises(ValueError, match="Hypothesis references"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).update(updated)


def test_failed_update_preserves_original(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    data = original.model_dump()
    data["title"] = "Unauthorized reference change"
    data["evidence_ids"] = (uuid4(),)

    updated = Investigation.model_validate(data)

    with (
        pytest.raises(ValueError, match="Evidence references"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).update(updated)

    with database_session(session_factory) as session:
        restored = InvestigationRepository(session).get(original.id)

        assert restored == original


def test_update_transaction_rollback(session_factory):
    original = make_investigation()

    with database_session(session_factory) as session:
        InvestigationRepository(session).add(original)

    data = original.model_dump()
    data["title"] = "Temporary update"
    data["updated_at"] = original.updated_at + timedelta(seconds=1)

    updated = Investigation.model_validate(data)

    with (
        pytest.raises(RuntimeError, match="Simulated failure"),
        database_session(session_factory) as session,
    ):
        InvestigationRepository(session).update(updated)

        raise RuntimeError("Simulated failure")

    with database_session(session_factory) as session:
        restored = InvestigationRepository(session).get(original.id)

        assert restored == original
