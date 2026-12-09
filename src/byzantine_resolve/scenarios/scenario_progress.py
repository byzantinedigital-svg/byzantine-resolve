"""Runtime progress for simulated troubleshooting scenarios."""

from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from byzantine_resolve.scenarios.diagnostic_action import (
    DiagnosticAction,
)
from byzantine_resolve.scenarios.scenario_definition import (
    ScenarioDefinition,
)


class ScenarioProgressError(Exception):
    """Raised when a scenario progress rule is violated."""


class ScenarioProgress(BaseModel):
    """Track completed and available diagnostic actions."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    scenario: ScenarioDefinition

    completed_action_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_progress(self) -> Self:
        """Ensure completed actions follow valid dependencies."""

        completed: set[str] = set()

        for action_id in self.completed_action_ids:
            if action_id in completed:
                raise ValueError("Duplicate completed diagnostic action.")

            try:
                action = self.scenario.get_action(action_id)
            except LookupError as exc:
                raise ValueError(f"Unknown completed action: {action_id}") from exc

            if not set(action.prerequisites).issubset(completed):
                raise ValueError(f"Unmet prerequisites for action: {action_id}")

            completed.add(action_id)

        return self

    @property
    def completed_count(self) -> int:
        """Return the number of completed diagnostic actions."""

        return len(self.completed_action_ids)

    @property
    def total_count(self) -> int:
        """Return the total number of diagnostic actions."""

        return len(self.scenario.actions)

    @property
    def completion_percentage(self) -> float:
        """Calculate diagnostic progress as a percentage."""

        return round(
            self.completed_count / self.total_count * 100,
            2,
        )

    @property
    def is_complete(self) -> bool:
        """Determine whether all diagnostic actions are complete."""

        return self.completed_count == self.total_count

    def available_actions(self) -> tuple[DiagnosticAction, ...]:
        """Return unlocked actions that have not been completed."""

        completed = set(self.completed_action_ids)

        return tuple(
            action
            for action in self.scenario.actions
            if action.id not in completed and set(action.prerequisites).issubset(completed)
        )

    def locked_actions(self) -> tuple[DiagnosticAction, ...]:
        """Return actions with unmet prerequisites."""

        completed = set(self.completed_action_ids)

        return tuple(
            action
            for action in self.scenario.actions
            if action.id not in completed and not set(action.prerequisites).issubset(completed)
        )

    def complete_action(self, action_id: str) -> Self:
        """Complete an available action and return new progress."""

        try:
            action = self.scenario.get_action(action_id)
        except LookupError as exc:
            raise ScenarioProgressError(f"Unknown diagnostic action: {action_id}") from exc

        completed = set(self.completed_action_ids)

        if action_id in completed:
            raise ScenarioProgressError("Diagnostic action has already been completed.")

        if not set(action.prerequisites).issubset(completed):
            raise ScenarioProgressError("Diagnostic action prerequisites are not satisfied.")

        return type(self)(
            scenario=self.scenario,
            completed_action_ids=(
                *self.completed_action_ids,
                action_id,
            ),
        )
