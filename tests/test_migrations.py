"""Automated Alembic migration and schema integrity tests."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from byzantine_resolve.db.engine import create_database_engine

PROJECT_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_TABLES = {
    "alembic_version",
    "investigations",
    "evidence",
    "hypotheses",
    "evidence_associations",
    "scenario_sessions",
    "scenario_actions",
    "scenario_hypotheses",
}


@pytest.fixture
def migration_config(tmp_path, monkeypatch):
    database_path = tmp_path / "migration_test.db"
    database_url = f"sqlite:///{database_path.as_posix()}"

    monkeypatch.setenv(
        "BYZANTINE_DATABASE_URL",
        database_url,
    )

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option(
        "script_location",
        str(PROJECT_ROOT / "migrations"),
    )

    return config, database_url


@pytest.fixture
def migrated_engine(migration_config):
    config, database_url = migration_config

    command.upgrade(config, "head")

    engine = create_database_engine(database_url)

    try:
        yield engine
    finally:
        engine.dispose()


def test_migration_creates_all_tables(migrated_engine):
    assert set(inspect(migrated_engine).get_table_names()) == EXPECTED_TABLES


def test_migration_records_revision(migrated_engine):
    with migrated_engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()

    assert revision == "ce1101653c8e"


def test_migrated_database_integrity(migrated_engine):
    with migrated_engine.connect() as connection:
        result = connection.execute(text("PRAGMA integrity_check")).scalar_one()

    assert result == "ok"


def test_migrated_database_foreign_keys_enabled(
    migrated_engine,
):
    with migrated_engine.connect() as connection:
        result = connection.execute(text("PRAGMA foreign_keys")).scalar_one()

    assert result == 1


def test_migrated_database_has_no_foreign_key_violations(
    migrated_engine,
):
    with migrated_engine.connect() as connection:
        violations = connection.execute(text("PRAGMA foreign_key_check")).fetchall()

    assert violations == []


def test_migration_matches_models(migration_config):
    config, _ = migration_config

    command.upgrade(config, "head")
    command.check(config)


def test_migration_upgrade_is_repeatable(migration_config):
    config, database_url = migration_config

    command.upgrade(config, "head")
    command.upgrade(config, "head")

    engine = create_database_engine(database_url)

    try:
        assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES
    finally:
        engine.dispose()


def test_migration_preserves_root_cause_constraint(
    migrated_engine,
):
    foreign_keys = inspect(migrated_engine).get_foreign_keys("investigations")

    constraints = {item["name"]: item for item in foreign_keys}

    constraint = constraints["fk_investigation_root_cause"]

    assert constraint["constrained_columns"] == [
        "root_cause_hypothesis_id",
        "id",
    ]

    assert constraint["referred_columns"] == [
        "id",
        "investigation_id",
    ]

    assert constraint["referred_table"] == "hypotheses"


def test_migration_preserves_confirmed_evidence_constraint(
    migrated_engine,
):
    foreign_keys = inspect(migrated_engine).get_foreign_keys("evidence_associations")

    constraints = {item["name"]: item for item in foreign_keys}

    constraint = constraints["fk_association_confirmed_evidence"]

    assert constraint["constrained_columns"] == [
        "evidence_id",
        "investigation_id",
        "evidence_status",
    ]

    assert constraint["referred_columns"] == [
        "id",
        "investigation_id",
        "status",
    ]

    assert constraint["referred_table"] == "evidence"
    assert constraint["options"]["ondelete"] == "RESTRICT"
    assert constraint["options"]["onupdate"] == "RESTRICT"


def test_destructive_downgrade_is_blocked(migration_config):
    config, _ = migration_config

    command.upgrade(config, "head")

    with pytest.raises(
        RuntimeError,
        match="Destructive downgrade",
    ):
        command.downgrade(config, "base")


def test_blocked_downgrade_preserves_schema(migration_config):
    config, database_url = migration_config

    command.upgrade(config, "head")

    with pytest.raises(
        RuntimeError,
        match="Destructive downgrade",
    ):
        command.downgrade(config, "base")

    engine = create_database_engine(database_url)

    try:
        assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES

        with engine.connect() as connection:
            revision = connection.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one()

        assert revision == "ce1101653c8e"
    finally:
        engine.dispose()


def test_blocked_downgrade_preserves_records(migration_config):
    from datetime import UTC, datetime
    from uuid import uuid4

    from byzantine_resolve.db.models import InvestigationRecord
    from byzantine_resolve.db.session import (
        create_session_factory,
        database_session,
    )

    config, database_url = migration_config

    command.upgrade(config, "head")

    engine = create_database_engine(database_url)
    session_factory = create_session_factory(engine)

    investigation_id = uuid4()
    now = datetime.now(UTC)

    try:
        with database_session(session_factory) as session:
            session.add(
                InvestigationRecord(
                    id=investigation_id,
                    title="Downgrade protection test",
                    description="This investigation must survive.",
                    category="cybersecurity",
                    mode="professional",
                    status="open",
                    severity="high",
                    created_at=now,
                    updated_at=now,
                )
            )

        with pytest.raises(
            RuntimeError,
            match="Destructive downgrade",
        ):
            command.downgrade(config, "base")

        with database_session(session_factory) as session:
            stored = session.get(
                InvestigationRecord,
                investigation_id,
            )

            assert stored is not None
            assert stored.title == "Downgrade protection test"
            assert stored.status == "open"
            assert stored.severity == "high"
    finally:
        engine.dispose()
