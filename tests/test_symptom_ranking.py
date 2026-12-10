import pytest

from byzantine_resolve.copilot import (
    AdvisoryRequest,
    DemoProvider,
    DiagnosticOption,
    symptom_relevance,
)


@pytest.mark.parametrize(
    ("problem", "diagnostic"),
    [
        ("Websites will not load", "nslookup example.com"),
        ("Network connectivity failure", "ping gateway"),
        ("Account locked", "Inspect account lockout"),
        ("High memory usage", "Inspect process memory"),
        ("Suspicious privileged login", "Review authentication audit"),
        ("Phishing email reported", "Inspect email headers"),
    ],
)
def test_relevant_diagnostic(problem, diagnostic):
    assert symptom_relevance(problem, diagnostic) > 0


def test_unrelated_diagnostic():
    assert symptom_relevance("High memory usage", "nslookup") == 0


def test_case_insensitive_matching():
    assert symptom_relevance("WEBSITE FAILURE", "NSLOOKUP") == 20


def test_relevance_score_is_capped():
    assert (
        symptom_relevance(
            "DNS network login memory suspicious phishing",
            "DNS ping authentication memory audit email",
        )
        == 40
    )


def test_empty_problem():
    assert symptom_relevance("", "nslookup") == 0


def test_copilot_prefers_relevant_diagnostic():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Websites will not load.",
            available_actions=(
                DiagnosticOption(
                    action_id="gateway",
                    title="Test gateway connectivity",
                    command="ping 192.168.1.1",
                ),
                DiagnosticOption(
                    action_id="dns",
                    title="Test DNS resolution",
                    command="nslookup example.com",
                ),
            ),
        )
    )

    assert "Diagnostic command: nslookup example.com" in response.guidance
    assert "Diagnostic command: ping" not in response.guidance
    assert "Matches reported symptom keywords" in response.guidance
    assert response.advisory_only is True


def test_copilot_preserves_order_without_match():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="Unknown issue",
            available_actions=(
                DiagnosticOption(
                    action_id="first",
                    title="First diagnostic",
                    command="ipconfig /all",
                ),
                DiagnosticOption(
                    action_id="second",
                    title="Second diagnostic",
                    command="nslookup example.com",
                ),
            ),
        )
    )

    assert "Diagnostic command: ipconfig /all" in response.guidance
    assert "No symptom match" in response.guidance


def test_copilot_only_recommends_available_actions():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="DNS failure",
            available_actions=(
                DiagnosticOption(
                    action_id="gateway",
                    title="Test gateway",
                    command="ping 192.168.1.1",
                ),
            ),
        )
    )

    assert "Diagnostic command: ping 192.168.1.1" in response.guidance
    assert "nslookup" not in response.guidance


def test_copilot_does_not_invent_diagnostic():
    response = DemoProvider().advise(
        AdvisoryRequest(
            question="Recommend the next diagnostic.",
            reported_problem="DNS failure",
        )
    )

    assert "No additional diagnostic actions" in response.guidance
    assert "Diagnostic command:" not in response.guidance
