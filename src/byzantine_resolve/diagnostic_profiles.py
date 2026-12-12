"""Explicit diagnostic capability metadata.

Profiles describe diagnostic capabilities, not expected results.
No scenario answer keys or simulated outputs are imported.
"""

from types import MappingProxyType

from pydantic import BaseModel, ConfigDict, Field


class DiagnosticProfile(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
    )

    area: str = Field(min_length=1, max_length=100)
    information_value: int = Field(ge=0, le=30, strict=True)
    efficiency: int = Field(ge=0, le=10, strict=True)


def profile(area, information, efficiency):
    return DiagnosticProfile(
        area=area,
        information_value=information,
        efficiency=efficiency,
    )


_PROFILES = MappingProxyType(
    {
        "check_ip": profile("network_configuration", 25, 10),
        "ping_gateway": profile("local_connectivity", 20, 10),
        "ping_external": profile("external_connectivity", 25, 10),
        "test_dns": profile("name_resolution", 25, 10),
        "test_alternate_dns": profile("name_resolution", 25, 10),
        "compare_configuration": profile("network_configuration", 30, 6),
        "review_error": profile("reported_symptoms", 20, 10),
        "check_dc": profile("domain_connectivity", 25, 9),
        "check_account": profile("account_configuration", 25, 8),
        "review_events": profile("authentication_records", 30, 6),
        "baseline": profile("resource_utilization", 25, 9),
        "processes": profile("process_resources", 25, 10),
        "disk": profile("storage_health", 25, 8),
        "trend": profile("process_resources", 30, 6),
        "alert": profile("alert_context", 20, 9),
        "identity": profile("account_owner_verification", 25, 6),
        "change": profile("access_authorization", 25, 7),
        "correlate": profile("cross_source_correlation", 30, 4),
        "email": profile("message_analysis", 25, 8),
        "user": profile("employee_report", 20, 6),
        "audit": profile("cloud_activity", 25, 7),
        "correlation": profile("cross_source_correlation", 30, 4),
    }
)


def get_diagnostic_profile(action_id: str) -> DiagnosticProfile | None:
    """Return known metadata without inventing unknown capabilities."""

    return _PROFILES.get(action_id)


def evidence_gap_score(
    action_id: str,
    completed_action_ids: tuple[str, ...],
) -> int:
    """Estimate investigation coverage, not evidence reliability."""

    candidate = get_diagnostic_profile(action_id)

    if candidate is None:
        return 0

    completed_profiles = (get_diagnostic_profile(identifier) for identifier in completed_action_ids)

    area_explored = any(
        completed is not None and completed.area == candidate.area
        for completed in completed_profiles
    )

    return 10 if area_explored else 20
