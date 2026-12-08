"""Core investigation model for Byzantine Resolve."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from byzantine_resolve.models.enums import (
    InvestigationCategory,
    InvestigationMode,
    InvestigationStatus,
    Severity,
)


class Investigation(BaseModel):
    """A structured IT support or cybersecurity investigation."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    id: UUID = Field(default_factory=uuid4)

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)

    category: InvestigationCategory
    mode: InvestigationMode = InvestigationMode.LEARNING
    status: InvestigationStatus = InvestigationStatus.OPEN
    severity: Severity = Severity.MEDIUM

    evidence_ids: tuple[UUID, ...] = ()
    hypothesis_ids: tuple[UUID, ...] = ()

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC)
    )

    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC)
    )

    root_cause_hypothesis_id: UUID | None = None

    resolution_summary: str | None = None
    resolved_by: str | None = None
    resolved_at: datetime | None = None

    @model_validator(mode="after")
    def validate_investigation(self):
        """Enforce investigation integrity and resolution rules."""

        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("Duplicate evidence references.")

        if len(set(self.hypothesis_ids)) != len(self.hypothesis_ids):
            raise ValueError("Duplicate hypothesis references.")

        if (
            self.root_cause_hypothesis_id is not None
            and self.root_cause_hypothesis_id not in self.hypothesis_ids
        ):
            raise ValueError(
                "Root cause must reference an investigation hypothesis."
            )

        if self.updated_at < self.created_at:
            raise ValueError(
                "Updated timestamp cannot precede creation."
            )

        if self.status in (
            InvestigationStatus.RESOLVED,
            InvestigationStatus.CLOSED,
        ):
            if not self.evidence_ids:
                raise ValueError(
                    "Resolution requires evidence."
                )

            if self.root_cause_hypothesis_id is None:
                raise ValueError(
                    "Resolution requires a root cause hypothesis."
                )

            if not self.resolution_summary or not self.resolution_summary.strip():
                raise ValueError("Resolution summary is required.")

            if not self.resolved_by or not self.resolved_by.strip():
                raise ValueError("Resolution requires an investigator.")

            if self.resolved_at is None:
                raise ValueError("Resolution timestamp is required.")

            if self.resolved_at < self.created_at:
                raise ValueError(
                    "Resolution cannot precede creation."
                )

            if self.resolved_at > self.updated_at:
                raise ValueError(
                    "Resolution cannot follow the last update."
                )

        return self
