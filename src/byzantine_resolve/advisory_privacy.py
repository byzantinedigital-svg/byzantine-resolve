"""Local preparation of sanitized advisory payloads.

Sanitized payloads are not authorization for external transmission.
Original investigation records and advisory requests remain unchanged.
"""

from collections import Counter
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from byzantine_resolve.copilot import AdvisoryRequest
from byzantine_resolve.privacy import RedactionFinding, sanitize_text


class SanitizedObservation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str
    status: str


class SanitizedDiagnostic(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reference: str
    title: str
    command: str


class SanitizedAdvisoryPayload(BaseModel):
    """Separate representation of locally sanitized advisory data."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    question: str
    reported_problem: str
    observations: tuple[str, ...]
    evidence_context: tuple[SanitizedObservation, ...]
    available_actions: tuple[SanitizedDiagnostic, ...]
    completed_action_references: tuple[str, ...]


@dataclass(frozen=True)
class AdvisorySanitizationResult:
    """Sanitized payload and non-sensitive detection metadata."""

    payload: SanitizedAdvisoryPayload
    findings: tuple[RedactionFinding, ...]

    @property
    def replacements(self) -> int:
        return sum(finding.count for finding in self.findings)

    @property
    def contains_sensitive_data(self) -> bool:
        return self.replacements > 0


def sanitize_advisory_request(
    request: AdvisoryRequest,
) -> AdvisorySanitizationResult:
    """Prepare a separate sanitized payload without mutating the request."""

    counts: Counter[str] = Counter()

    def clean(value: str) -> str:
        result = sanitize_text(value)

        for finding in result.findings:
            counts[finding.category] += finding.count

        return result.text

    references: dict[str, str] = {}

    def reference_for(action_id: str) -> str:
        if action_id not in references:
            references[action_id] = f"action_{len(references) + 1}"

        return references[action_id]

    payload = SanitizedAdvisoryPayload(
        question=clean(request.question),
        reported_problem=clean(request.reported_problem),
        observations=tuple(
            clean(observation)
            for observation in request.observations
        ),
        evidence_context=tuple(
            SanitizedObservation(
                title=clean(observation.title),
                status=observation.status,
            )
            for observation in request.evidence_context
        ),
        available_actions=tuple(
            SanitizedDiagnostic(
                reference=reference_for(action.action_id),
                title=clean(action.title),
                command=clean(action.command),
            )
            for action in request.available_actions
        ),
        completed_action_references=tuple(
            reference_for(action_id)
            for action_id in request.completed_action_ids
        ),
    )

    findings = tuple(
        RedactionFinding(category=category, count=count)
        for category, count in sorted(counts.items())
    )

    return AdvisorySanitizationResult(
        payload=payload,
        findings=findings,
    )
