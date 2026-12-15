"""Local privacy utilities for advisory request preparation.

Pattern-based redaction reduces accidental disclosure but does not
guarantee that content is safe for external transmission.

This module performs no network operations or command execution.
"""

import re
from dataclasses import dataclass

MAX_INPUT_LENGTH = 100_000


@dataclass(frozen=True)
class RedactionFinding:
    """Non-sensitive metadata describing detected information."""

    category: str
    count: int


@dataclass(frozen=True)
class SanitizationResult:
    """Sanitized text and non-sensitive redaction metadata."""

    text: str
    findings: tuple[RedactionFinding, ...]

    @property
    def replacements(self) -> int:
        return sum(finding.count for finding in self.findings)

    @property
    def contains_sensitive_data(self) -> bool:
        return self.replacements > 0


_PATTERNS = (
    (
        "private_key",
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----"
            r"[\s\S]*?"
            r"-----END [A-Z ]*PRIVATE KEY-----"
        ),
        "[REDACTED_PRIVATE_KEY]",
    ),
    (
        "credential",
        re.compile(
            r"(?im)\b(?:password|passwd|pwd|api[_ -]?key|"
            r"access[_ -]?token|refresh[_ -]?token|"
            r"client[_ -]?secret|secret|token)"
            r"\s*[:=]\s*[^\r\n]+"
        ),
        "[REDACTED_CREDENTIAL]",
    ),
    (
        "bearer_token",
        re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"),
        "[REDACTED_TOKEN]",
    ),
    (
        "email",
        re.compile(
            r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b"
        ),
        "[REDACTED_EMAIL]",
    ),
    (
        "ipv4",
        re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
        "[REDACTED_IP]",
    ),
    (
        "mac_address",
        re.compile(
            r"(?i)\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b"
        ),
        "[REDACTED_MAC]",
    ),
    (
        "windows_user_path",
        re.compile(r"(?i)\b[A-Z]:\\Users\\[^\\\r\n]+"),
        "[REDACTED_USER_PATH]",
    ),
    (
        "linux_user_path",
        re.compile(r"/(?:home|Users)/[^/\s]+"),
        "[REDACTED_USER_PATH]",
    ),
)


def sanitize_text(text: str) -> SanitizationResult:
    """Redact recognized sensitive patterns without retaining raw matches."""

    if not isinstance(text, str):
        raise TypeError("Sanitization input must be a string.")

    if len(text) > MAX_INPUT_LENGTH:
        raise ValueError("Sanitization input exceeds size limit.")

    findings = []

    for category, pattern, replacement in _PATTERNS:
        text, count = pattern.subn(replacement, text)

        if count:
            findings.append(
                RedactionFinding(
                    category=category,
                    count=count,
                )
            )

    return SanitizationResult(
        text=text,
        findings=tuple(findings),
    )
