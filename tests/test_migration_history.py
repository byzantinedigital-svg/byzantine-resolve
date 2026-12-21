"""Verify populated historical investigations survive classification migration."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import MetaData, Table, select, text

from byzantine_resolve.db.engine import create_database_engine

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_populated_history_survives_classification_migration(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'history.db').as_posix()}"
    monkeypatch.setenv("BYZANTINE_DATABASE_URL", url)
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    command.upgrade(config, "ce1101653c8e")
    engine = create_database_engine(url)
    case_id, legacy_id, evidence_id, hypothesis_id = (uuid4() for _ in range(4))
    now = datetime.now(UTC)
    names = (
        "investigations", "evidence", "hypotheses", "evidence_associations",
        "scenario_sessions", "scenario_actions", "scenario_hypotheses",
    )
    try:
        metadata = MetaData()
        tables = {name: Table(name, metadata, autoload_with=engine) for name in names}
        # SQLite reflection represents UUID columns as character columns.
        case, legacy, evidence, hypothesis = (
            value.hex for value in (case_id, legacy_id, evidence_id, hypothesis_id)
        )
        with engine.begin() as conn:
            def insert(name, **values):
                conn.execute(tables[name].insert().values(**values))

            for identifier, title in ((case, "Historical DNS case"), (legacy, "Legacy case")):
                insert(
                    "investigations", id=identifier, title=title,
                    description="Historical investigation", category="it_support",
                    mode="professional", status="in_progress", severity="medium",
                    created_at=now, updated_at=now,
                )
            insert("scenario_sessions", investigation_id=case,
                   scenario_id="dns_failure", scenario_version=1)
            insert(
                "evidence", id=evidence, investigation_id=case, title="DNS configuration",
                description="Incorrect DNS address", source="demo_simulation",
                source_reference="dns_failure/v1/check_ip", status="confirmed",
                created_at=now, verified_by="Reviewer", verification_notes="Checked output",
                verified_at=now,
            )
            insert(
                "hypotheses", id=hypothesis, investigation_id=case, title="DNS misconfiguration",
                description="Incorrect resolver", status="confirmed", created_at=now,
                resolution_notes="Supported by configuration", resolved_by="Reviewer",
                resolved_at=now,
            )
            insert("evidence_associations", investigation_id=case, evidence_id=evidence,
                   hypothesis_id=hypothesis, relationship="supporting", evidence_status="confirmed")
            insert("scenario_actions", investigation_id=case, action_id="check_ip",
                   sequence=1, evidence_id=evidence, completed_at=now)
            insert("scenario_hypotheses", investigation_id=case, definition_id="dns_configuration",
                   hypothesis_id=hypothesis)
            conn.execute(tables["investigations"].update().where(
                tables["investigations"].c.id == case
            ).values(status="resolved", root_cause_hypothesis_id=hypothesis,
                     resolution_summary="Resolver configuration identified", resolved_by="Reviewer",
                     resolved_at=now))

        def snapshot():
            with engine.connect() as conn:
                return {
                    name: set(conn.execute(select(table)).tuples().all())
                    for name, table in tables.items()
                }

        before = snapshot()
        command.upgrade(config, "head")
        assert snapshot() == before
        with engine.connect() as conn:
            classifications = dict(conn.execute(text(
                "SELECT id, investigation_type FROM investigations"
            )).all())
            assert classifications == {case: "simulation", legacy: "legacy"}
            assert conn.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).all() == []
    finally:
        engine.dispose()
