"""Offline advisory provider and conservative redaction preview.

No network transport, command execution, or investigation mutation.
"""

import re
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class DiagnosticOption(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    action_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    command: str = Field(min_length=1, max_length=500)


class ObservationContext(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    title: str = Field(min_length=1, max_length=200)
    status: Literal["unverified", "confirmed", "contradicted"]


class AdvisoryRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    question: str = Field(min_length=1, max_length=4000)
    observations: tuple[str, ...] = Field(default=(), max_length=20)
    evidence_context: tuple[ObservationContext, ...] = Field(default=(), max_length=20)
    available_actions: tuple[DiagnosticOption, ...] = Field(default=(), max_length=100)


class AdvisoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str
    guidance: str
    advisory_only: Literal[True] = True


class AdvisoryProvider(Protocol):
    def advise(self, request: AdvisoryRequest) -> AdvisoryResponse: ...


class DemoProvider:
    """Deterministic offline guidance; not a generative model."""

    def advise(self, request: AdvisoryRequest) -> AdvisoryResponse:
        if request.available_actions:
            action = request.available_actions[0]

            guidance = (
                f"Recommended next action: {action.title}\n"
                f"Diagnostic command: {action.command}\n"
                "Review the diagnostic result before drawing conclusions. "
                "Determine whether the observation supports or contradicts "
                "an existing hypothesis."
            )
        else:
            guidance = (
                "No additional diagnostic actions are currently available. "
                "Review collected observations and evaluate the existing "
                "hypotheses before reaching a conclusion."
            )

        unverified = sum(e.status == "unverified" for e in request.evidence_context)
        confirmed = sum(e.status == "confirmed" for e in request.evidence_context)
        contradicted = sum(e.status == "contradicted" for e in request.evidence_context)

        evidence_guidance = []

        if unverified:
            evidence_guidance.append(
                f"Evidence review: {unverified} unverified observation(s). "
                "Review these before drawing conclusions."
            )

        if confirmed:
            evidence_guidance.append(
                f"Evidence analysis: {confirmed} confirmed observation(s). "
                "Evaluate their relationship to existing hypotheses."
            )

        if contradicted:
            evidence_guidance.append(
                f"Evidence caution: {contradicted} contradicted observation(s). "
                "Do not rely on these as confirmed evidence."
            )

        if evidence_guidance:
            guidance += "\n\n" + "\n".join(evidence_guidance)

        return AdvisoryResponse(
            provider="demo",
            guidance=f"{guidance}\nDo not treat this advisory as verified evidence.",
        )


@dataclass(frozen=True)
class RedactionPreview:
    text: str
    replacements: int


_PATTERNS = (
    (
        re.compile(
            r"(?im)\b(?:password|passwd|api[_ -]?key|token|secret)"
            r"\s*[:=]\s*[^\r\n]+"
        ),
        "[REDACTED_SECRET]",
    ),
    (
        re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"),
        "[REDACTED_TOKEN]",
    ),
    (
        re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
        "[REDACTED_IP]",
    ),
)


def preview_redaction(text: str) -> RedactionPreview:
    """Preview common sensitive patterns; never certify text as safe."""
    if len(text) > 100_000:
        raise ValueError("Redaction input exceeds size limit.")

    count = 0

    for pattern, replacement in _PATTERNS:
        text, replaced = pattern.subn(replacement, text)
        count += replaced

    return RedactionPreview(text=text, replacements=count)
