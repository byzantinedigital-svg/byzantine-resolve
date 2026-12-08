"""Evidence models and verification safeguards."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from byzantine_resolve.models.enums import EvidenceSource, EvidenceStatus


class Evidence(BaseModel):
    """A traceable piece of investigation evidence."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    id: UUID = Field(default_factory=uuid4)
    investigation_id: UUID

    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10000)

    source: EvidenceSource
    source_reference: str = Field(min_length=1, max_length=500)

    status: EvidenceStatus = EvidenceStatus.UNVERIFIED

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC)
    )

    verified_by: str | None = None
    verification_notes: str | None = None
    verified_at: datetime | None = None

    @model_validator(mode="after")
    def validate_verification(self):
        """Enforce evidence verification requirements."""

        if self.status != EvidenceStatus.UNVERIFIED:
            if self.source == EvidenceSource.AI_GENERATED:
                raise ValueError(
                    "AI-generated evidence cannot be directly verified."
                )

            if not self.verified_by or not self.verified_by.strip():
                raise ValueError("Verified evidence requires a verifier.")

            if not self.verification_notes or not self.verification_notes.strip():
                raise ValueError("Verification notes are required.")

            if self.verified_at is None:
                raise ValueError("Verification timestamp is required.")

        return self
