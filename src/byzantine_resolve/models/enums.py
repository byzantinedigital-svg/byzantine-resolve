"""Standard classifications for investigations and evidence."""

from enum import StrEnum


class InvestigationCategory(StrEnum):
    IT_SUPPORT = "it_support"
    CYBERSECURITY = "cybersecurity"

class InvestigationType(StrEnum):
    LEGACY = "legacy"
    SIMULATION = "simulation"
    CUSTOM = "custom"


class InvestigationStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CLOSED = "closed"


class InvestigationMode(StrEnum):
    LEARNING = "learning"
    PROFESSIONAL = "professional"


class EvidenceSource(StrEnum):
    USER_REPORTED = "user_reported"
    COMMAND_OUTPUT = "command_output"
    LOG_FILE = "log_file"
    DOCUMENTATION = "documentation"
    DEMO_SIMULATION = "demo_simulation"
    AI_GENERATED = "ai_generated"


class EvidenceStatus(StrEnum):
    UNVERIFIED = "unverified"
    CONFIRMED = "confirmed"
    CONTRADICTED = "contradicted"


class HypothesisStatus(StrEnum):
    PROPOSED = "proposed"
    UNDER_INVESTIGATION = "under_investigation"
    SUPPORTED = "supported"
    CONFIRMED = "confirmed"
    ELIMINATED = "eliminated"


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
