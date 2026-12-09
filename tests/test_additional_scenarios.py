"""Exercise every new scenario through persistent simulated diagnostics."""

import pytest

from byzantine_resolve.db.base import Base
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.models.enums import EvidenceStatus
from byzantine_resolve.scenarios.additional import ADDITIONAL_SCENARIOS
from byzantine_resolve.scenarios.scenario_registry import DEFAULT_SCENARIO_REGISTRY
from byzantine_resolve.services.scenario_service import ScenarioService


@pytest.mark.parametrize("scenario", ADDITIONAL_SCENARIOS, ids=lambda s: s.id)
def test_persistent_training_case(scenario):
    engine = create_database_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        service = ScenarioService(create_session_factory(engine))
        case = service.start(scenario.id)
        assert len(case.hypothesis_ids) == len(scenario.hypotheses)
        assert DEFAULT_SCENARIO_REGISTRY.get(scenario.id) == scenario
        for action in scenario.actions:
            evidence = service.complete(case.id, action.id)
            assert evidence.status == EvidenceStatus.UNVERIFIED
            assert evidence.description == action.simulated_output
        assert service.progress(case.id).is_complete
    finally:
        engine.dispose()
