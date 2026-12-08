"""Hypothesis models for evidence-driven investigations."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from byzantine_resolve.models.enums import HypothesisStatus


class Hypothesis(BaseModel):
    """A potential explanation for an investigation finding."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    id: UUID = Field(default_factory=uuid4)
    investigation_id: UUID

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)

    status: HypothesisStatus = HypothesisStatus.PROPOSED

    supporting_evidence_ids: tuple[UUID, ...] = ()
    contradicting_evidence_ids: tuple[UUID, ...] = ()

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC)
    )

    resolution_notes: str | None = None
    resolved_by: str | None = None
    resolved_at: datetime | None = None

    @model_validator(mode="after")
    def validate_hypothesis(self):
        """Enforce evidence and resolution requirements."""

        supporting = set(self.supporting_evidence_ids)
        contradicting = set(self.contradicting_evidence_ids)

        if supporting & contradicting:
            raise ValueError(
                "Evidence cannot both support and contradict "
                "the same hypothesis."
            )

        if len(supporting) != len(self.supporting_evidence_ids):
            raise ValueError("Duplicate supporting evidence.")

        if len(contradicting) != len(self.contradicting_evidence_ids):
            raise ValueError("Duplicate contradicting evidence.")

        if self.status in (
            HypothesisStatus.SUPPORTED,
            HypothesisStatus.CONFIRMED,
        ) and not supporting:
            raise ValueError(
                "Supported hypotheses require supporting evidence."
            )

        if self.status == HypothesisStatus.ELIMINATED and not contradicting:
            raise ValueError(
                "Eliminated hypotheses require contradicting evidence."
            )

        if self.status in (
            HypothesisStatus.CONFIRMED,
            HypothesisStatus.ELIMINATED,
        ):
            if not self.resolved_by or not self.resolved_by.strip():
                raise ValueError("Resolution requires an investigator.")

            if not self.resolution_notes or not self.resolution_notes.strip():
                raise ValueError("Resolution notes are required.")

            if self.resolved_at is None:
                raise ValueError("Resolution timestamp is required.")

        return self
