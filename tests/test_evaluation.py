"""Evaluation checks for simulated investigations."""

import pytest

from byzantine_resolve.db.base import Base
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.models.enums import EvidenceStatus, HypothesisStatus
from byzantine_resolve.services.evaluation import evaluate
from byzantine_resolve.services.investigation_service import InvestigationService
from byzantine_resolve.services.scenario_service import ScenarioService


@pytest.mark.parametrize("correct", [True, False])
def test_evaluation_distinguishes_root_and_evidence(correct):
    engine = create_database_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        factory = create_session_factory(engine)
        simulations = ScenarioService(factory)
        cases = InvestigationService(factory)
        case = simulations.start("dns_failure")
        with pytest.raises(ValueError, match="only after resolution"):
            evaluate(simulations, case.id)
        for action in (
            "check_ip",
            "ping_gateway",
            "ping_external",
            "test_dns",
            "test_alternate_dns",
            "compare_configuration",
        ):
            evidence = simulations.complete(case.id, action)
        cases.verify_evidence(
            case.id, evidence.id, EvidenceStatus.CONFIRMED, "Reviewer", "Reviewed observation"
        )
        title = "Incorrect DNS server configuration" if correct else "Gateway connectivity failure"
        hypothesis = next(h for h in cases.list_hypotheses(case.id) if h.title == title)
        cases.associate_evidence(case.id, hypothesis.id, evidence.id, True)
        cases.resolve_hypothesis(
            case.id, hypothesis.id, HypothesisStatus.CONFIRMED, "Reviewer", "Recorded conclusion"
        )
        cases.resolve_investigation(case.id, hypothesis.id, "Simulation conclusion", "Reviewer")
        result = evaluate(simulations, case.id)
        assert result.correct_root_cause is correct
        assert result.verified_observations == 1
        assert result.expected_links == 10
        assert result.correct_links == int(correct)
        assert result.unexpected_links == int(not correct)
        cases.close_investigation(case.id)
        assert evaluate(simulations, case.id) == result
    finally:
        engine.dispose()
