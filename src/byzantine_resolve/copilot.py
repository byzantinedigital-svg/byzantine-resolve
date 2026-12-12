"""Offline advisory provider and conservative redaction preview.

No network transport, command execution, or investigation mutation.
"""

import re
from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from byzantine_resolve.diagnostic_profiles import (
    evidence_gap_score,
    get_diagnostic_profile,
)
from byzantine_resolve.prioritization import (
    DiagnosticCandidate,
    rank_diagnostics,
)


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
    reported_problem: str = Field(default="", max_length=10000)
    observations: tuple[str, ...] = Field(default=(), max_length=20)
    evidence_context: tuple[ObservationContext, ...] = Field(default=(), max_length=20)
    available_actions: tuple[DiagnosticOption, ...] = Field(default=(), max_length=100)
    completed_action_ids: tuple[str, ...] = Field(default=(), max_length=100)


class AdvisoryResponse(BaseModel):
    """Advisory guidance with optional structured diagnostic recommendations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str
    guidance: str
    advisory_only: Literal[True] = True

    recommendation: DiagnosticCandidate | None = None
    alternatives: tuple[DiagnosticCandidate, ...] = Field(
        default=(),
        max_length=99,
    )
    recommendation_reason: str = Field(
        default="",
        max_length=2000,
    )


class AdvisoryProvider(Protocol):
    def advise(self, request: AdvisoryRequest) -> AdvisoryResponse: ...


_SYMPTOM_RULES = (
    (
        ("website", "browse", "dns", "name resolution"),
        ("dns", "nslookup", "resolver"),
    ),
    (
        ("network", "connectivity", "connection"),
        ("gateway", "connectivity", "ping", "ipconfig"),
    ),
    (
        ("locked", "lockout", "login", "password", "sign in", "log in"),
        ("account", "authentication", "lockout", "login", "sign in", "log in"),
    ),
    (
        ("slow", "memory", "performance", "cpu"),
        ("memory", "process", "performance", "cpu"),
    ),
    (
        ("suspicious", "privileged", "unauthorized"),
        ("authentication", "session", "privilege", "audit"),
    ),
    (
        ("phishing", "file access", "email"),
        ("email", "file", "access", "audit"),
    ),
)


def symptom_relevance(problem: str, diagnostic: str) -> int:
    """Score explicit symptom-to-diagnostic keyword matches."""

    problem = problem.casefold().replace("-", " ")
    diagnostic = diagnostic.casefold().replace("-", " ")

    matches = sum(
        any(word in problem for word in symptoms)
        and any(word in diagnostic for word in diagnostics)
        for symptoms, diagnostics in _SYMPTOM_RULES
    )

    score = matches * 20

    # Prioritize diagnostics addressing a specific reported symptom.
    browsing_failure = any(
        phrase in problem
        for phrase in (
            "websites will not load",
            "websites won't load",
            "cannot browse",
            "unable to browse",
            "cannot resolve",
            "name resolution failure",
        )
    )

    dns_diagnostic = any(keyword in diagnostic for keyword in ("dns", "nslookup", "resolver"))

    if browsing_failure and dns_diagnostic:
        score += 10

    return min(score, 40)


class DemoProvider:
    """Deterministic offline guidance; not a generative model."""

    def advise(self, request: AdvisoryRequest) -> AdvisoryResponse:
        completed = set(request.completed_action_ids)

        remaining_actions = tuple(
            option
            for option in request.available_actions
            if option.action_id not in completed
        )

        recommendation = None
        alternatives = ()
        reason = ""

        if remaining_actions:
            candidates = []

            for option in remaining_actions:
                profile = get_diagnostic_profile(option.action_id)

                candidates.append(
                    DiagnosticCandidate(
                        action_id=option.action_id,
                        title=option.title,
                        command=option.command,
                        relevance=symptom_relevance(
                            request.reported_problem,
                            f"{option.title} {option.command}",
                        ),
                        information_value=(profile.information_value if profile else 0),
                        evidence_gap=evidence_gap_score(
                            option.action_id,
                            request.completed_action_ids,
                        ),
                        efficiency=profile.efficiency if profile else 0,
                    )
                )

            ranked = rank_diagnostics(tuple(candidates))
            recommendation = ranked[0]
            alternatives = ranked[1:]

            action = recommendation

            reason = (
                "Matches reported symptom keywords." if action.relevance else "No symptom match."
            )
            reason += (
                " Ranked using symptom relevance, diagnostic information "
                "value, investigation coverage, and efficiency."
            )

            guidance = (
                f"Recommended next action: {action.title}\n"
                f"Diagnostic command: {action.command}\n"
                f"Recommendation reason: {reason}\n"
                f"Symptom relevance: {action.relevance}/40\n"
                f"Diagnostic priority score: {action.score}/100\n"
                f"Scoring breakdown: {action.explanation}\n"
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
            recommendation=recommendation,
            alternatives=alternatives,
            recommendation_reason=reason,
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
