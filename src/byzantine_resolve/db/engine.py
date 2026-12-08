"""Local SQLite database engine configuration."""

from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.pool import StaticPool


def create_database_engine(database_url: str) -> Engine:
    """Create a local SQLite engine with integrity safeguards."""

    url = make_url(database_url)

    if url.drivername not in ("sqlite", "sqlite+pysqlite"):
        raise ValueError(
            "Only local SQLite databases are permitted."
        )

    if (
        url.host is not None
        or url.username is not None
        or url.password is not None
        or url.port is not None
        or url.query
    ):
        raise ValueError(
            "Unsupported SQLite connection configuration."
        )

    database = url.database

    if not database:
        raise ValueError(
            "An explicit SQLite database location is required."
        )

    if database == ":memory:":
        engine = create_engine(
            url,
            echo=False,
            hide_parameters=True,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    else:
        path = Path(database).resolve()

        if database.startswith("file:") or path.drive.startswith("\\\\"):
            raise ValueError(
                "Only standard local database paths are permitted."
            )

        path.parent.mkdir(parents=True, exist_ok=True)

        engine = create_engine(
            url.set(database=str(path)),
            echo=False,
            hide_parameters=True,
            connect_args={"timeout": 10},
        )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        """Enable SQLite foreign key enforcement."""

        cursor = dbapi_connection.cursor()

        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    return engine
