"""Validated diagnostic action definitions."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DiagnosticAction(BaseModel):
    """A predefined, simulated troubleshooting action."""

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

    title: str = Field(min_length=1, max_length=200)

    description: str = Field(min_length=1, max_length=2000)

    command: str = Field(min_length=1, max_length=500)

    simulated_output: str = Field(
        min_length=1,
        max_length=20000,
    )

    learning_explanation: str = Field(
        min_length=1,
        max_length=5000,
    )

    prerequisites: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_prerequisites(self):
        """Reject invalid prerequisite relationships."""

        if self.id in self.prerequisites:
            raise ValueError("An action cannot require itself.")

        if len(self.prerequisites) != len(set(self.prerequisites)):
            raise ValueError("Duplicate prerequisites are not permitted.")

        if any(not item.strip() for item in self.prerequisites):
            raise ValueError("Prerequisite identifiers cannot be empty.")

        return self
