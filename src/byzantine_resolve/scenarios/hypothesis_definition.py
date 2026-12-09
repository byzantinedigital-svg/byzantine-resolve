"""Validated scenario hypothesis definitions."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class HypothesisDefinition(BaseModel):
    """A predefined hypothesis with diagnostic evidence mappings."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    id: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$",
    )

    title: str = Field(
        min_length=1,
        max_length=200,
    )

    description: str = Field(
        min_length=1,
        max_length=5000,
    )

    supporting_action_ids: tuple[str, ...] = ()

    contradicting_action_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_evidence_mappings(self) -> Self:
        """Reject invalid diagnostic evidence mappings."""

        supporting = set(self.supporting_action_ids)
        contradicting = set(self.contradicting_action_ids)

        if not supporting and not contradicting:
            raise ValueError("A hypothesis requires at least one evidence mapping.")

        if len(supporting) != len(self.supporting_action_ids):
            raise ValueError("Duplicate supporting action identifiers.")

        if len(contradicting) != len(self.contradicting_action_ids):
            raise ValueError("Duplicate contradicting action identifiers.")

        if supporting.intersection(contradicting):
            raise ValueError("An action cannot both support and contradict the same hypothesis.")

        if any(not action_id.strip() for action_id in supporting.union(contradicting)):
            raise ValueError("Action identifiers cannot be empty.")

        return self
