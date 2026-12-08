"""Database session and transaction management."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker


def create_session_factory(
    engine: Engine,
) -> sessionmaker[Session]:
    """Create a factory for independent database sessions."""

    return sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


@contextmanager
def database_session(
    session_factory: sessionmaker[Session],
) -> Iterator[Session]:
    """Manage a database session and its transaction."""

    session = session_factory()

    try:
        yield session
        session.commit()

    except BaseException:
        session.rollback()
        raise

    finally:
        session.close()
