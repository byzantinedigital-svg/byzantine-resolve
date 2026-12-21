"""Transactional, offline scenario sessions; no commands are executed."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from byzantine_resolve.db.models import (
    ScenarioActionRecord,
    ScenarioHypothesisRecord,
    ScenarioSessionRecord,
)
from byzantine_resolve.db.session import database_session
from byzantine_resolve.models.enums import (
    EvidenceSource,
    InvestigationMode,
    InvestigationStatus,
    InvestigationType,
)
from byzantine_resolve.models.evidence import Evidence
from byzantine_resolve.models.hypothesis import Hypothesis
from byzantine_resolve.models.investigation import Investigation
from byzantine_resolve.scenarios.scenario_progress import ScenarioProgress
from byzantine_resolve.scenarios.scenario_registry import (
    DEFAULT_SCENARIO_REGISTRY,
    ScenarioRegistry,
)
from byzantine_resolve.services.unit_of_work import InvestigationUnitOfWork


class ScenarioService:
    """Persist simulation progress and evidence in the same transaction."""

    def __init__(
        self, factory: sessionmaker[Session], registry: ScenarioRegistry = DEFAULT_SCENARIO_REGISTRY
    ):
        self.factory = factory
        self.registry = registry

    def start(self, scenario_id: str, mode: InvestigationMode = InvestigationMode.LEARNING):
        scenario = self.registry.get(scenario_id)
        with database_session(self.factory) as session:
            session.execute(text("BEGIN IMMEDIATE"))
            work = InvestigationUnitOfWork(session)
            investigation = work.investigations.add(
                 Investigation(
                    title=scenario.title,
                    description=scenario.initial_report,
                    category=scenario.category,
                    investigation_type=InvestigationType.SIMULATION,
                    severity=scenario.severity,
                    mode=mode,
                    status=InvestigationStatus.IN_PROGRESS,
                )
            )
            session.add(
                ScenarioSessionRecord(
                    investigation_id=investigation.id,
                    scenario_id=scenario.id,
                    scenario_version=scenario.version,
                )
            )
            session.flush()
            for definition in scenario.hypotheses:
                hypothesis = work.hypotheses.add(
                    Hypothesis(
                        investigation_id=investigation.id,
                        title=definition.title,
                        description=definition.description,
                    )
                )
                session.add(
                    ScenarioHypothesisRecord(
                        investigation_id=investigation.id,
                        definition_id=definition.id,
                        hypothesis_id=hypothesis.id,
                    )
                )
            session.flush()
            return work.investigations.get(investigation.id)

    def _progress(self, session: Session, investigation_id: UUID) -> ScenarioProgress:
        record = session.get(ScenarioSessionRecord, investigation_id)
        if record is None:
            raise LookupError("Scenario session not found.")
        scenario = self.registry.get(record.scenario_id, record.scenario_version)
        actions = session.scalars(
            select(ScenarioActionRecord)
            .where(ScenarioActionRecord.investigation_id == investigation_id)
            .order_by(ScenarioActionRecord.sequence)
        ).all()
        return ScenarioProgress(
            scenario=scenario, completed_action_ids=tuple(a.action_id for a in actions)
        )

    def progress(self, investigation_id: UUID) -> ScenarioProgress:
        """Internal view only: includes the simulation answer key."""
        with database_session(self.factory) as session:
            return self._progress(session, investigation_id)

    def complete(self, investigation_id: UUID, action_id: str) -> Evidence:
        with database_session(self.factory) as session:
            session.execute(text("BEGIN IMMEDIATE"))
            work = InvestigationUnitOfWork(session)
            progress = self._progress(session, investigation_id)
            updated = progress.complete_action(action_id)
            action = progress.scenario.get_action(action_id)
            evidence = work.evidence.add(
                Evidence(
                    investigation_id=investigation_id,
                    title=action.title,
                    description=action.simulated_output,
                    source=EvidenceSource.DEMO_SIMULATION,
                    source_reference=f"{progress.scenario.id}/v{progress.scenario.version}/{action.id}",
                )
            )
            session.add(
                ScenarioActionRecord(
                    investigation_id=investigation_id,
                    action_id=action.id,
                    sequence=updated.completed_count,
                    evidence_id=evidence.id,
                    completed_at=datetime.now(UTC),
                )
            )
            session.flush()
            investigation = work.investigations.get(investigation_id)
            data = investigation.model_dump()
            data["updated_at"] = datetime.now(UTC)
            work.investigations.update(Investigation.model_validate(data))
            return evidence
