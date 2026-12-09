"""Offline training cases; all outputs are fictional and commands are display-only."""

from byzantine_resolve.models.enums import InvestigationCategory, Severity
from byzantine_resolve.scenarios.diagnostic_action import DiagnosticAction
from byzantine_resolve.scenarios.hypothesis_definition import HypothesisDefinition
from byzantine_resolve.scenarios.scenario_definition import ScenarioDefinition


def action(key, title, command, output, explanation, prerequisites=()):
    return DiagnosticAction(
        id=key,
        title=title,
        description=title,
        command=command,
        simulated_output=output,
        learning_explanation=explanation,
        prerequisites=prerequisites,
    )


def hypothesis(key, title, description, supporting=(), contradicting=()):
    return HypothesisDefinition(
        id=key,
        title=title,
        description=description,
        supporting_action_ids=supporting,
        contradicting_action_ids=contradicting,
    )


AD_SCENARIO = ScenarioDefinition(
    id="ad_authentication",
    title="Domain sign-in failure",
    description="Investigate a domain workstation sign-in problem.",
    initial_report="A user cannot sign in to a domain workstation after repeated attempts.",
    category=InvestigationCategory.IT_SUPPORT,
    actions=(
        action(
            "review_error",
            "Review sign-in error",
            "Review help desk ticket",
            "Domain sign-in rejected; account status not yet established.",
            "The symptom alone does not establish the cause.",
        ),
        action(
            "check_dc",
            "Check domain controller discovery",
            "nltest /dsgetdc:corp.example",
            "DC: DC01.corp.example; discovery successful.",
            "Discovery works; this does not prove every domain service is healthy.",
            ("review_error",),
        ),
        action(
            "check_account",
            "Review directory account",
            "Get-ADUser labuser -Properties LockedOut,Enabled",
            "Enabled: True\nLockedOut: True",
            "The account is enabled but locked.",
            ("review_error",),
        ),
        action(
            "review_events",
            "Review domain authentication records",
            "Review authorized DC event export",
            "Event 4740: labuser locked out; preceding failed sign-ins recorded.",
            "The lockout event corroborates directory status; investigate the source before unlocking.",
            ("check_account", "check_dc"),
        ),
    ),
    hypotheses=(
        hypothesis(
            "dc_unreachable",
            "Domain controller discovery failure",
            "The workstation cannot discover a DC.",
            contradicting=("check_dc",),
        ),
        hypothesis(
            "disabled_account",
            "Disabled account",
            "The directory account is disabled.",
            contradicting=("check_account",),
        ),
        hypothesis(
            "account_lockout",
            "Account lockout",
            "The account is locked after failed sign-ins.",
            supporting=("check_account", "review_events"),
        ),
    ),
    expected_root_cause_id="account_lockout",
)

PERFORMANCE_SCENARIO = ScenarioDefinition(
    id="windows_performance",
    title="Slow Windows workstation",
    description="Investigate sustained resource pressure.",
    initial_report="A workstation becomes unresponsive during routine office work.",
    category=InvestigationCategory.IT_SUPPORT,
    actions=(
        action(
            "baseline",
            "Review resource counters",
            "Review Performance Monitor capture",
            "CPU: 18%; available memory: 210 MB; sustained paging; disk latency: 4 ms.",
            "Low available memory and paging suggest memory pressure.",
        ),
        action(
            "processes",
            "Inspect process memory",
            "Get-Process | Sort-Object PrivateMemorySize64 -Descending",
            "ReportSync: 6.8 GB private memory; next process: 320 MB.",
            "A large process is a lead, not proof of a leak.",
            ("baseline",),
        ),
        action(
            "disk",
            "Review storage health",
            "Review storage diagnostic export",
            "No reported storage errors; latency within baseline.",
            "Storage evidence does not support a primary disk fault.",
            ("baseline",),
        ),
        action(
            "trend",
            "Compare process memory trend",
            "Review historical process counters",
            "ReportSync private memory: 0.4 GB, 2.1 GB, 4.5 GB, 6.8 GB during repeated identical jobs; no release after completion.",
            "The trend supports abnormal memory retention; escalate with logs and avoid claiming a repair.",
            ("processes", "disk"),
        ),
    ),
    hypotheses=(
        hypothesis(
            "cpu_pressure",
            "Sustained CPU saturation",
            "CPU is saturated during the incident.",
            contradicting=("baseline",),
        ),
        hypothesis(
            "disk_fault",
            "Primary storage fault",
            "Storage failure is driving the slowdown.",
            contradicting=("disk",),
        ),
        hypothesis(
            "memory_retention",
            "Abnormal process memory retention",
            "ReportSync causes memory pressure.",
            supporting=("baseline", "processes", "trend"),
        ),
    ),
    expected_root_cause_id="memory_retention",
)

AUTH_SCENARIO = ScenarioDefinition(
    id="suspicious_authentication",
    title="Suspicious privileged sign-in",
    description="Triage a fictional identity security alert.",
    initial_report="Monitoring flagged a privileged sign-in outside the expected access pattern.",
    category=InvestigationCategory.CYBERSECURITY,
    severity=Severity.HIGH,
    actions=(
        action(
            "alert",
            "Review alert context",
            "Review identity alert export",
            "Successful privileged sign-in from unfamiliar device; alert ID LAB-101.",
            "An unfamiliar device is suspicious, not proof of compromise.",
        ),
        action(
            "identity",
            "Verify account owner report",
            "Review verified help desk callback record",
            "Account owner denies initiating the sign-in or authorizing a delegate.",
            "Independent user confirmation increases concern.",
            ("alert",),
        ),
        action(
            "change",
            "Review approved access records",
            "Review change management export",
            "No approved maintenance or delegated access for this session.",
            "No approved change was found; absence alone is not proof.",
            ("alert",),
        ),
        action(
            "correlate",
            "Correlate identity and endpoint records",
            "Review authorized session audit export",
            "Session LAB-101 linked to unmanaged device; incident team confirmed unauthorized session through independent investigation.",
            "Escalate for approved containment and preserve evidence.",
            ("identity", "change"),
        ),
    ),
    hypotheses=(
        hypothesis(
            "owner_activity",
            "Authorized owner activity",
            "The owner initiated the session.",
            contradicting=("identity", "correlate"),
        ),
        hypothesis(
            "maintenance",
            "Approved maintenance",
            "The session was approved delegated maintenance.",
            contradicting=("change", "correlate"),
        ),
        hypothesis(
            "unauthorized_session",
            "Unauthorized privileged session",
            "The privileged session was unauthorized.",
            supporting=("identity", "correlate"),
        ),
    ),
    expected_root_cause_id="unauthorized_session",
)

PHISHING_SCENARIO = ScenarioDefinition(
    id="phishing_exfiltration",
    title="Phishing and suspicious file access",
    description="Investigate a fictional email and cloud audit incident.",
    initial_report="An employee reported a suspicious sign-in email and unusual file access alerts.",
    category=InvestigationCategory.CYBERSECURITY,
    severity=Severity.HIGH,
    actions=(
        action(
            "email",
            "Inspect reported message",
            "Review sanitized message header export",
            "Sender: support@untrusted.example; link host: login.untrusted.example; impersonates internal support.",
            "Inspect sanitized records without opening links.",
        ),
        action(
            "user",
            "Review employee report",
            "Review verified incident interview",
            "Employee reports entering credentials into the linked page.",
            "Treat credentials as potentially compromised.",
            ("email",),
        ),
        action(
            "audit",
            "Review cloud audit records",
            "Review authorized cloud audit export",
            "Unexpected session LAB-202 accessed restricted files; download events succeeded.",
            "Successful download events support data exposure, but do not establish downstream distribution.",
            ("email",),
        ),
        action(
            "correlation",
            "Correlate incident records",
            "Review incident team correlation report",
            "Incident team confirmed LAB-202 was unauthorized and linked to the reported phishing event; restricted file downloads confirmed.",
            "Escalate for containment, impact assessment and evidence preservation.",
            ("user", "audit"),
        ),
    ),
    hypotheses=(
        hypothesis(
            "benign_message",
            "Legitimate support message",
            "The message was legitimate internal support.",
            contradicting=("email", "correlation"),
        ),
        hypothesis(
            "no_access",
            "No unauthorized file access",
            "The alert did not involve unauthorized file access.",
            contradicting=("correlation",),
        ),
        hypothesis(
            "phishing_access",
            "Phishing-linked unauthorized file access",
            "Phishing led to unauthorized session and downloads.",
            supporting=("email", "user", "audit", "correlation"),
        ),
    ),
    expected_root_cause_id="phishing_access",
)

ADDITIONAL_SCENARIOS = (AD_SCENARIO, PERFORMANCE_SCENARIO, AUTH_SCENARIO, PHISHING_SCENARIO)
