"""Persistent evidence association repository."""

from uuid import UUID

from sqlalchemy.orm import Session

from byzantine_resolve.db.models import EvidenceAssociationRecord
from byzantine_resolve.models.enums import (
    EvidenceSource,
    EvidenceStatus,
    HypothesisStatus,
    InvestigationStatus,
)
from byzantine_resolve.models.hypothesis import Hypothesis
from byzantine_resolve.repositories.evidence_repository import (
    EvidenceRepository,
)
from byzantine_resolve.repositories.hypothesis_repository import (
    HypothesisRepository,
)
from byzantine_resolve.repositories.investigation_repository import (
    InvestigationRepository,
)


class EvidenceAssociationRepository:
    """Associate confirmed evidence with investigative hypotheses."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._investigations = InvestigationRepository(session)
        self._evidence = EvidenceRepository(session)
        self._hypotheses = HypothesisRepository(session)

    def associate(
        self,
        investigation_id: UUID,
        hypothesis_id: UUID,
        evidence_id: UUID,
        supports: bool,
    ) -> Hypothesis:
        """Associate verified evidence and refresh hypothesis status."""
        investigation = self._investigations.get(investigation_id)

        if investigation is None:
            raise LookupError("Investigation not found.")

        if investigation.status in (
            InvestigationStatus.RESOLVED,
            InvestigationStatus.CLOSED,
        ):
            raise ValueError("Cannot associate evidence in a finalized investigation.")

        hypothesis = self._hypotheses.get(
            investigation_id,
            hypothesis_id,
        )

        if hypothesis is None:
            raise LookupError("Hypothesis not found in this investigation.")

        if hypothesis.status in (
            HypothesisStatus.CONFIRMED,
            HypothesisStatus.ELIMINATED,
        ):
            raise ValueError("Finalized hypotheses cannot be modified.")

        evidence = self._evidence.get(
            investigation_id,
            evidence_id,
        )

        if evidence is None:
            raise LookupError("Evidence not found in this investigation.")

        if evidence.source == EvidenceSource.AI_GENERATED:
            raise ValueError("AI-generated evidence cannot establish a conclusion.")

        if evidence.status != EvidenceStatus.CONFIRMED:
            raise ValueError("Only confirmed evidence may support a conclusion.")

        if not isinstance(supports, bool):
            raise TypeError("Evidence association requires a boolean decision.")

        if (
            evidence_id in hypothesis.supporting_evidence_ids
            or evidence_id in hypothesis.contradicting_evidence_ids
        ):
            raise ValueError("Evidence is already associated with this hypothesis.")

        association = EvidenceAssociationRecord(
            investigation_id=investigation_id,
            hypothesis_id=hypothesis_id,
            evidence_id=evidence_id,
            relationship=("supporting" if supports else "contradicting"),
            evidence_status="confirmed",
        )

        self._session.add(association)
        self._session.flush()

        return self._hypotheses.refresh_status(
            investigation_id,
            hypothesis_id,
        )
