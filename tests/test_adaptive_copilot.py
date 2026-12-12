"""Integration tests for adaptive diagnostic recommendations."""

from byzantine_resolve.copilot import (
    AdvisoryRequest,
    DemoProvider,
    DiagnosticOption,
)


def option(action_id, title, command):
    return DiagnosticOption(
        action_id=action_id,
        title=title,
        command=command,
    )


def test_copilot_displays_full_priority_score():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Websites will not load.",
            available_actions=(option("test_dns", "Test DNS resolution", "nslookup example.com"),),
        )
    )

    assert "Diagnostic priority score: 85/100" in response.guidance
    assert "Relevance: 30/40" in response.guidance
    assert "Information value: 25/30" in response.guidance
    assert "Evidence gaps: 20/20" in response.guidance
    assert "Efficiency: 10/10" in response.guidance


def test_copilot_reduces_score_for_explored_area():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Websites will not load.",
            completed_action_ids=("test_dns",),
            available_actions=(
                option(
                    "test_alternate_dns",
                    "Test alternate DNS",
                    "nslookup example.com",
                ),
            ),
        )
    )

    assert "Evidence gaps: 10/20" in response.guidance
    assert "Diagnostic priority score: 75/100" in response.guidance


def test_copilot_prioritizes_unexplored_area():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Unknown issue",
            completed_action_ids=("test_dns",),
            available_actions=(
                option(
                    "test_alternate_dns",
                    "Test alternate DNS",
                    "nslookup example.com",
                ),
                option("check_ip", "Check IP configuration", "ipconfig /all"),
            ),
        )
    )

    assert "Recommended next action: Check IP configuration" in response.guidance
    assert "Diagnostic priority score: 55/100" in response.guidance


def test_copilot_uses_information_value_and_efficiency():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Unknown issue",
            available_actions=(
                option("ping_gateway", "Test gateway", "ping 192.168.1.1"),
                option("check_ip", "Check IP configuration", "ipconfig /all"),
            ),
        )
    )

    assert "Recommended next action: Check IP configuration" in response.guidance


def test_unknown_profile_does_not_invent_scores():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            available_actions=(option("unknown_action", "Unknown diagnostic", "example"),),
        )
    )

    assert "Diagnostic priority score: 0/100" in response.guidance
    assert "Information value: 0/30" in response.guidance
    assert "Evidence gaps: 0/20" in response.guidance
    assert "Efficiency: 0/10" in response.guidance


def test_equal_scores_preserve_available_action_order():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            available_actions=(
                option("first", "First diagnostic", "example1"),
                option("second", "Second diagnostic", "example2"),
            ),
        )
    )

    assert "Recommended next action: First diagnostic" in response.guidance


def test_adaptive_copilot_remains_advisory_only():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            available_actions=(option("check_ip", "Check IP configuration", "ipconfig /all"),),
        )
    )

    assert response.advisory_only is True
    assert response.provider == "demo"
    assert "Do not treat this advisory as verified evidence." in response.guidance


def test_adaptive_copilot_is_deterministic():
    request = AdvisoryRequest(
        question="Recommend the next diagnostic.",
        reported_problem="Websites will not load.",
        available_actions=(
            option("check_ip", "Check IP configuration", "ipconfig /all"),
            option("test_dns", "Test DNS resolution", "nslookup example.com"),
        ),
    )

    provider = DemoProvider()

    assert provider.advise(request) == provider.advise(request)


def test_copilot_excludes_completed_diagnostic():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Websites will not load.",
            completed_action_ids=("test_dns",),
            available_actions=(
                option("test_dns", "Test DNS resolution", "nslookup example.com"),
                option("check_ip", "Check IP configuration", "ipconfig /all"),
            ),
        )
    )

    assert "Recommended next action: Check IP configuration" in response.guidance
    assert "Recommended next action: Test DNS resolution" not in response.guidance


def test_copilot_allows_alternative_diagnostic_in_explored_area():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Websites will not load.",
            completed_action_ids=("test_dns",),
            available_actions=(
                option("test_dns", "Test DNS resolution", "nslookup example.com"),
                option(
                    "test_alternate_dns",
                    "Test alternate DNS",
                    "nslookup example.com 8.8.8.8",
                ),
            ),
        )
    )

    assert "Recommended next action: Test alternate DNS" in response.guidance
    assert "Evidence gaps: 10/20" in response.guidance


def test_copilot_handles_all_diagnostics_completed():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            completed_action_ids=("test_dns", "check_ip"),
            available_actions=(
                option("test_dns", "Test DNS resolution", "nslookup example.com"),
                option("check_ip", "Check IP configuration", "ipconfig /all"),
            ),
        )
    )

    assert "No additional diagnostic actions" in response.guidance
    assert "hypotheses" in response.guidance
    assert "Recommended next action:" not in response.guidance
    assert response.advisory_only is True


def test_copilot_ranks_remaining_diagnostics():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Unknown issue",
            completed_action_ids=("compare_configuration",),
            available_actions=(
                option(
                    "compare_configuration",
                    "Compare configuration",
                    "ipconfig /all",
                ),
                option("ping_gateway", "Test gateway", "ping 192.168.1.1"),
                option("test_dns", "Test DNS resolution", "nslookup example.com"),
            ),
        )
    )

    assert "Recommended next action: Test DNS resolution" in response.guidance
    assert "Diagnostic priority score: 55/100" in response.guidance