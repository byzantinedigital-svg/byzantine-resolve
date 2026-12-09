"""Persistent scenario integration tests."""

import pytest
from sqlalchemy import select

from byzantine_resolve.db.base import Base
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.models import ScenarioActionRecord
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.models.enums import EvidenceSource, EvidenceStatus
from byzantine_resolve.scenarios.scenario_progress import ScenarioProgressError
from byzantine_resolve.services.investigation_service import InvestigationService
from byzantine_resolve.services.scenario_service import ScenarioService


def test_persistent_scenario(tmp_path):
    url = f"sqlite:///{(tmp_path / 'scenario.db').as_posix()}"
    engine = create_database_engine(url)
    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)
    service = ScenarioService(factory)
    case = service.start("dns_failure")
    assert len(case.hypothesis_ids) == 4
    with pytest.raises(ScenarioProgressError):
        service.complete(case.id, "test_dns")
    evidence = service.complete(case.id, "check_ip")
    assert evidence.source == EvidenceSource.DEMO_SIMULATION
    assert evidence.status == EvidenceStatus.UNVERIFIED
    with pytest.raises(ScenarioProgressError):
        service.complete(case.id, "check_ip")
    engine.dispose()
    engine = create_database_engine(url)
    factory = create_session_factory(engine)
    try:
        service = ScenarioService(factory)
        assert service.progress(case.id).completed_action_ids == ("check_ip",)
        assert InvestigationService(factory).list_evidence(case.id) == (evidence,)
        for action in (
            "test_dns",
            "ping_gateway",
            "ping_external",
            "test_alternate_dns",
            "compare_configuration",
        ):
            service.complete(case.id, action)
        assert service.progress(case.id).is_complete
        with factory() as session:
            assert len(session.scalars(select(ScenarioActionRecord)).all()) == 6
    finally:
        engine.dispose()
