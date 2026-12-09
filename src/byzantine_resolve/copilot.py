"""Offline advisory provider and conservative redaction preview.

No network transport, command execution, or investigation mutation.
"""

import re
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class AdvisoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=4000)
    observations: tuple[str, ...] = Field(default=(), max_length=20)


class AdvisoryResponse(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    provider: str
    guidance: str
    advisory_only: bool = True


class AdvisoryProvider(Protocol):
    def advise(self, request: AdvisoryRequest) -> AdvisoryResponse: ...


class DemoProvider:
    """Deterministic offline guidance; not a generative model."""

    def advise(self, request: AdvisoryRequest) -> AdvisoryResponse:
        return AdvisoryResponse(
            provider="demo",
            guidance=(
                "Review the reported symptoms and verify the provenance of each "
                "observation. Choose a read-only diagnostic that distinguishes "
                "competing explanations. Record the result before deciding "
                "whether it supports or contradicts a hypothesis. "
                "Do not treat this advisory as verified evidence."
            ),
        )


@dataclass(frozen=True)
class RedactionPreview:
    text: str
    replacements: int


_PATTERNS = (
    (
        re.compile(r"(?im)\b(?:password|passwd|api[_ -]?key|token|secret)\s*[:=]\s*[^\r\n]+"),
        "[REDACTED_SECRET]",
    ),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"), "[REDACTED_TOKEN]"),
    (re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[REDACTED_IP]"),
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
