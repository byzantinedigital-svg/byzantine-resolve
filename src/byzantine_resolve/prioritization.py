"""Transparent, deterministic diagnostic prioritization."""

from pydantic import BaseModel, ConfigDict, Field


class DiagnosticCandidate(BaseModel):
    """An available diagnostic and its explicit scoring factors."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    action_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    command: str = Field(min_length=1, max_length=500)

    relevance: int = Field(default=0, ge=0, le=40, strict=True)
    information_value: int = Field(default=0, ge=0, le=30, strict=True)
    evidence_gap: int = Field(default=0, ge=0, le=20, strict=True)
    efficiency: int = Field(default=0, ge=0, le=10, strict=True)

    @property
    def score(self) -> int:
        return self.relevance + self.information_value + self.evidence_gap + self.efficiency

    @property
    def explanation(self) -> str:
        return (
            f"Relevance: {self.relevance}/40; "
            f"Information value: {self.information_value}/30; "
            f"Evidence gaps: {self.evidence_gap}/20; "
            f"Efficiency: {self.efficiency}/10."
        )


def rank_diagnostics(
    candidates: tuple[DiagnosticCandidate, ...],
) -> tuple[DiagnosticCandidate, ...]:
    """Rank available diagnostics without modifying the input."""

    identifiers = [candidate.action_id for candidate in candidates]

    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Duplicate diagnostic candidates are not permitted.")

    return tuple(
        sorted(
            candidates,
            key=lambda candidate: -candidate.score,
        )
    )


def recommend_diagnostic(
    candidates: tuple[DiagnosticCandidate, ...],
) -> DiagnosticCandidate | None:
    """Return the highest-ranked available diagnostic."""

    ranked = rank_diagnostics(candidates)
    return ranked[0] if ranked else None
