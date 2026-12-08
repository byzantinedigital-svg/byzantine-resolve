"""Alembic migration environment for Byzantine Resolve."""

from logging.config import fileConfig

from alembic import context

from byzantine_resolve.config import Settings
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Prevent migrations from bypassing the local database engine."""
    raise RuntimeError(
        "Offline migrations are disabled. Use the approved local SQLite database engine."
    )


def run_migrations_online() -> None:
    """Run migrations using the approved database engine."""
    settings = Settings()

    engine = create_database_engine(settings.database_url)

    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
                compare_type=True,
                compare_server_default=True,
            )

            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
