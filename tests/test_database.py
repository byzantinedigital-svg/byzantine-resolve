"""Tests for database connections and transaction safeguards."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import (
    create_session_factory,
    database_session,
)


@pytest.fixture
def engine():
    database_engine = create_database_engine("sqlite:///:memory:")

    yield database_engine

    database_engine.dispose()


@pytest.fixture
def session_factory(engine):
    return create_session_factory(engine)


def test_database_connection(engine):
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))
        assert result.scalar() == 1


def test_foreign_keys_enabled(engine):
    with engine.connect() as connection:
        result = connection.exec_driver_sql(
            "PRAGMA foreign_keys"
        )

        assert result.scalar() == 1


def test_sql_logging_disabled(engine):
    assert engine.echo is False
    assert engine.hide_parameters is True


@pytest.mark.parametrize(
    "database_url",
    [
        "postgresql://localhost/resolve",
        "mysql://localhost/resolve",
        "sqlite://remote-server/resolve.db",
        "sqlite://user:password@localhost/resolve.db",
        "sqlite:///resolve.db?mode=ro",
        "sqlite://",
        "sqlite:///file:resolve.db",
    ],
)
def test_reject_unsupported_database_urls(database_url):
    with pytest.raises(ValueError):
        create_database_engine(database_url)


def test_session_connection(session_factory):
    with database_session(session_factory) as session:
        result = session.execute(text("SELECT 1"))

        assert result.scalar() == 1


def test_independent_sessions(session_factory):
    first = session_factory()
    second = session_factory()

    try:
        assert first is not second
    finally:
        first.close()
        second.close()


def test_successful_transaction(engine, session_factory):
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE records (id INTEGER PRIMARY KEY)"
        )

    with database_session(session_factory) as session:
        session.execute(
            text("INSERT INTO records (id) VALUES (1)")
        )

    with database_session(session_factory) as session:
        result = session.execute(
            text("SELECT COUNT(*) FROM records")
        )

        assert result.scalar() == 1


def test_failed_transaction_rolls_back(
    engine, session_factory
):
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE records (id INTEGER PRIMARY KEY)"
        )

    with pytest.raises(RuntimeError), database_session(session_factory) as session:
        session.execute(
            text("INSERT INTO records (id) VALUES (1)")
        )

        raise RuntimeError("Simulated transaction failure")

    with database_session(session_factory) as session:
        result = session.execute(
            text("SELECT COUNT(*) FROM records")
        )

        assert result.scalar() == 0


def test_foreign_key_constraint_enforced(
    engine, session_factory
):
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE investigations "
            "(id INTEGER PRIMARY KEY)"
        )

        connection.exec_driver_sql(
            "CREATE TABLE evidence "
            "(id INTEGER PRIMARY KEY, "
            "investigation_id INTEGER NOT NULL, "
            "FOREIGN KEY (investigation_id) "
            "REFERENCES investigations(id))"
        )

    with pytest.raises(IntegrityError), database_session(session_factory) as session:
        session.execute(
            text(
                "INSERT INTO evidence "
                "(id, investigation_id) VALUES (1, 999)"
            )
        )

    with database_session(session_factory) as session:
        result = session.execute(
            text("SELECT COUNT(*) FROM evidence")
        )

        assert result.scalar() == 0


def test_database_persistence(tmp_path):
    database_path = tmp_path / "resolve.db"
    database_url = f"sqlite:///{database_path.as_posix()}"

    first_engine = create_database_engine(database_url)

    try:
        with first_engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE records "
                "(id INTEGER PRIMARY KEY, name TEXT)"
            )

            connection.execute(
                text(
                    "INSERT INTO records (id, name) "
                    "VALUES (:id, :name)"
                ),
                {"id": 1, "name": "DNS investigation"},
            )
    finally:
        first_engine.dispose()

    assert database_path.exists()

    second_engine = create_database_engine(database_url)

    try:
        with second_engine.connect() as connection:
            result = connection.execute(
                text("SELECT name FROM records WHERE id = 1")
            )

            assert result.scalar() == "DNS investigation"
    finally:
        second_engine.dispose()
