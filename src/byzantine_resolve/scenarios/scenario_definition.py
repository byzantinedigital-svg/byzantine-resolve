"""Validated troubleshooting scenario definitions."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from byzantine_resolve.models.enums import (
    InvestigationCategory,
    Severity,
)
from byzantine_resolve.scenarios.diagnostic_action import (
    DiagnosticAction,
)
from byzantine_resolve.scenarios.hypothesis_definition import (
    HypothesisDefinition,
)


class ScenarioDefinition(BaseModel):
    """An immutable, predefined troubleshooting scenario."""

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

    version: int = Field(default=1, ge=1, le=2147483647, strict=True)

    title: str = Field(min_length=1, max_length=200)

    description: str = Field(min_length=1, max_length=5000)

    initial_report: str = Field(min_length=1, max_length=5000)

    category: InvestigationCategory

    severity: Severity = Severity.MEDIUM

    actions: tuple[DiagnosticAction, ...] = Field(
        min_length=1,
        max_length=100,
    )

    hypotheses: tuple[HypothesisDefinition, ...] = Field(
        default=(),
        max_length=50,
    )

    expected_root_cause_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        pattern=r"^[a-z][a-z0-9_]*$",
    )

    @model_validator(mode="after")
    def validate_action_dependencies(self) -> Self:
        """Reject duplicate, missing, and circular dependencies."""

        action_ids = {action.id for action in self.actions}

        if len(action_ids) != len(self.actions):
            raise ValueError("Duplicate diagnostic action identifiers.")

        for action in self.actions:
            for prerequisite in action.prerequisites:
                if prerequisite not in action_ids:
                    raise ValueError(f"Unknown prerequisite: {prerequisite}")

        completed: set[str] = set()

        while len(completed) < len(action_ids):
            available = {
                action.id
                for action in self.actions
                if action.id not in completed and set(action.prerequisites).issubset(completed)
            }

            if not available:
                raise ValueError("Circular diagnostic action dependencies.")

            completed.update(available)

        return self

    @model_validator(mode="after")
    def validate_hypotheses(self) -> Self:
        """Validate hypothesis references and expected root cause."""

        action_ids = {action.id for action in self.actions}

        hypothesis_ids = {hypothesis.id for hypothesis in self.hypotheses}

        if len(hypothesis_ids) != len(self.hypotheses):
            raise ValueError("Duplicate hypothesis identifiers.")

        for hypothesis in self.hypotheses:
            referenced_actions = set(hypothesis.supporting_action_ids) | set(
                hypothesis.contradicting_action_ids
            )

            unknown_actions = referenced_actions - action_ids

            if unknown_actions:
                raise ValueError(
                    f"Hypothesis {hypothesis.id} references "
                    f"unknown diagnostic actions: "
                    f"{', '.join(sorted(unknown_actions))}"
                )

        if self.expected_root_cause_id is not None:
            if self.expected_root_cause_id not in hypothesis_ids:
                raise ValueError("Expected root cause hypothesis does not exist.")

            root_cause = self.get_hypothesis(self.expected_root_cause_id)

            if not root_cause.supporting_action_ids:
                raise ValueError("Expected root cause requires supporting evidence.")

        return self

    def get_action(self, action_id: str) -> DiagnosticAction:
        """Retrieve a diagnostic action by identifier."""

        for action in self.actions:
            if action.id == action_id:
                return action

        raise LookupError(f"Diagnostic action not found: {action_id}")

    def get_hypothesis(
        self,
        hypothesis_id: str,
    ) -> HypothesisDefinition:
        """Retrieve a hypothesis definition by identifier."""

        for hypothesis in self.hypotheses:
            if hypothesis.id == hypothesis_id:
                return hypothesis

        raise LookupError(f"Hypothesis not found: {hypothesis_id}")
