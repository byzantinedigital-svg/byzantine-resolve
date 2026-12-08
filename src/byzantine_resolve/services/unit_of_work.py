"""Shared database context for investigation service operations."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session, sessionmaker

from byzantine_resolve.db.session import database_session
from byzantine_resolve.repositories.evidence_association_repository import (
    EvidenceAssociationRepository,
)
from byzantine_resolve.repositories.evidence_repository import (
    EvidenceRepository,
)
from byzantine_resolve.repositories.hypothesis_repository import (
    HypothesisRepository,
)
from byzantine_resolve.repositories.investigation_repository import (
    InvestigationRepository,
)


class InvestigationUnitOfWork:
    """Provide repositories sharing a single database transaction."""

    def __init__(self, session: Session) -> None:
        self.investigations = InvestigationRepository(session)
        self.evidence = EvidenceRepository(session)
        self.hypotheses = HypothesisRepository(session)
        self.associations = EvidenceAssociationRepository(session)


@contextmanager
def investigation_unit_of_work(
    session_factory: sessionmaker[Session],
) -> Iterator[InvestigationUnitOfWork]:
    """Commit or roll back a complete investigation operation."""

    with database_session(session_factory) as session:
        yield InvestigationUnitOfWork(session)
