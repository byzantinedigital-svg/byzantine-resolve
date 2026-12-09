"""Post-resolution simulation feedback, never an automatic evidence decision."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select

from byzantine_resolve.db.models import ScenarioActionRecord, ScenarioHypothesisRecord
from byzantine_resolve.db.session import database_session
from byzantine_resolve.models.enums import EvidenceStatus, InvestigationStatus
from byzantine_resolve.services.unit_of_work import InvestigationUnitOfWork


@dataclass(frozen=True)
class Evaluation:
    correct_root_cause: bool
    diagnostics_completed: int
    diagnostics_total: int
    verified_observations: int
    expected_links: int
    correct_links: int
    unexpected_links: int


def evaluate(service, investigation_id: UUID) -> Evaluation:
    """Score recorded relationships only after resolution; no free-text grading."""
    with database_session(service.factory) as session:
        work = InvestigationUnitOfWork(session)
        case = work.investigations.get(investigation_id)
        if case is None or case.status not in (
            InvestigationStatus.RESOLVED,
            InvestigationStatus.CLOSED,
        ):
            raise ValueError("Evaluation is available only after resolution.")
        progress = service._progress(session, investigation_id)
        scenario = progress.scenario
        mappings = session.scalars(
            select(ScenarioHypothesisRecord).where(
                ScenarioHypothesisRecord.investigation_id == investigation_id
            )
        ).all()
        identities = {m.definition_id: m.hypothesis_id for m in mappings}
        if set(identities) != {h.id for h in scenario.hypotheses}:
            raise LookupError("Stable hypothesis identities unavailable for this case.")
        if scenario.expected_root_cause_id is None:
            raise LookupError("No evaluation key for this scenario.")
        actions = session.scalars(
            select(ScenarioActionRecord).where(
                ScenarioActionRecord.investigation_id == investigation_id
            )
        ).all()
        evidence_ids = {a.action_id: a.evidence_id for a in actions}
        expected = set()
        total = 0
        actual = set()
        for definition in scenario.hypotheses:
            hid = identities[definition.id]
            hypothesis = work.hypotheses.get(investigation_id, hid)
            for supports, action_ids in (
                (True, definition.supporting_action_ids),
                (False, definition.contradicting_action_ids),
            ):
                total += len(action_ids)
                expected.update(
                    (hid, evidence_ids[a], supports) for a in action_ids if a in evidence_ids
                )
            actual.update((hid, eid, True) for eid in hypothesis.supporting_evidence_ids)
            actual.update((hid, eid, False) for eid in hypothesis.contradicting_evidence_ids)
        verified = sum(
            work.evidence.get(investigation_id, eid).status == EvidenceStatus.CONFIRMED
            for eid in evidence_ids.values()
        )
        return Evaluation(
            correct_root_cause=case.root_cause_hypothesis_id
            == identities[scenario.expected_root_cause_id],
            diagnostics_completed=progress.completed_count,
            diagnostics_total=progress.total_count,
            verified_observations=verified,
            expected_links=total,
            correct_links=len(expected & actual),
            unexpected_links=len(actual - expected),
        )
