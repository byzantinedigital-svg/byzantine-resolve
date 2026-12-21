"""End-to-end investigation persistence tests."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.models.enums import (
    EvidenceSource,
    EvidenceStatus,
    HypothesisStatus,
    InvestigationCategory,
    InvestigationMode,
    InvestigationStatus,
    InvestigationType,
)
from byzantine_resolve.services.investigation_service import (
    InvestigationService,
)


def test_complete_investigation_survives_restart(
    tmp_path,
    monkeypatch,
):
    database_path = tmp_path / "persistence_test.db"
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

    first_engine = create_database_engine(database_url)

    try:
        service = InvestigationService(create_session_factory(first_engine))

        investigation = service.create_investigation(
            title="DNS resolution failure",
            description="User cannot resolve domain names.",
            category=InvestigationCategory.IT_SUPPORT,
            mode=InvestigationMode.PROFESSIONAL,
        )

        assert investigation.investigation_type == InvestigationType.CUSTOM
        assert investigation.mode == InvestigationMode.PROFESSIONAL

        service.start_investigation(investigation.id)

        evidence = service.add_evidence(
            investigation_id=investigation.id,
            title="DNS lookup failure",
            description="DNS lookup timed out.",
            source=EvidenceSource.DEMO_SIMULATION,
            source_reference="Simulated nslookup output",
        )

        verified = service.verify_evidence(
            investigation_id=investigation.id,
            evidence_id=evidence.id,
            status=EvidenceStatus.CONFIRMED,
            verified_by="Test analyst",
            verification_notes="Reviewed simulated lookup output.",
        )

        hypothesis = service.add_hypothesis(
            investigation_id=investigation.id,
            title="DNS server unavailable",
            description="Configured DNS server is not responding.",
        )

        service.associate_evidence(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            evidence_id=evidence.id,
            supports=True,
        )

        confirmed = service.resolve_hypothesis(
            investigation_id=investigation.id,
            hypothesis_id=hypothesis.id,
            status=HypothesisStatus.CONFIRMED,
            resolved_by="Test analyst",
            resolution_notes="Simulated evidence supports the diagnosis.",
        )

        service.resolve_investigation(
            investigation_id=investigation.id,
            root_cause_hypothesis_id=hypothesis.id,
            resolution_summary="Simulated DNS failure diagnosed.",
            resolved_by="Test analyst",
        )

        closed = service.close_investigation(investigation.id)

        assert closed.status == InvestigationStatus.CLOSED
        assert closed.investigation_type == InvestigationType.CUSTOM

    finally:
        first_engine.dispose()

    assert database_path.is_file()

    second_engine = create_database_engine(database_url)

    try:
        restarted_service = InvestigationService(create_session_factory(second_engine))

        restored = restarted_service.get_investigation(investigation.id)

        restored_evidence = restarted_service.get_evidence(
            investigation.id,
            evidence.id,
        )

        restored_hypothesis = restarted_service.get_hypothesis(
            investigation.id,
            hypothesis.id,
        )

        assert restored == closed
        assert restored_evidence == verified
        assert restored_hypothesis == confirmed

        assert restored.status == InvestigationStatus.CLOSED

        assert restored.investigation_type == InvestigationType.CUSTOM

        assert restored.mode == InvestigationMode.PROFESSIONAL

        assert restored.root_cause_hypothesis_id == hypothesis.id

        assert restored_evidence.status == EvidenceStatus.CONFIRMED

        assert restored_hypothesis.status == HypothesisStatus.CONFIRMED

        assert evidence.id in restored_hypothesis.supporting_evidence_ids

        assert restarted_service.list_investigations() == (restored,)

        assert restarted_service.list_evidence(investigation.id) == (restored_evidence,)

        assert restarted_service.list_hypotheses(investigation.id) == (restored_hypothesis,)

    finally:
        second_engine.dispose()
