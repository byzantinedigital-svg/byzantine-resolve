import re

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from byzantine_resolve.dashboard import create_app


@pytest.fixture
def copilot_session(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'copilot.db').as_posix()}"
    monkeypatch.setenv("BYZANTINE_DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")

    with TestClient(create_app(url), base_url="http://localhost") as client:
        home = client.get("/dashboard")
        token = re.search(r'name="token" value="([^"]+)"', home.text)[1]
        yield client, token


def start_case(client, token, mode="learning"):
    response = client.post(
        "/dashboard",
        data={
            "token": token,
            "scenario": "dns_failure",
            "mode": mode,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    return response.headers["location"]


def get_panel(client, path):
    response = client.get(path)
    assert response.status_code == 200
    return response.text.split("<h2>Investigation Copilot</h2>", 1)[1].split("</section>", 1)[0]


@pytest.mark.parametrize("mode", ["learning", "professional"])
def test_copilot_initial_recommendation(copilot_session, mode):
    client, token = copilot_session
    path = start_case(client, token, mode)
    panel = get_panel(client, path)

    assert "Advisory only" in panel
    assert "Diagnostic command: ipconfig /all" in panel
    assert "Collected observations: 0" in panel
    assert "Confirmed observations: 0" in panel
    assert "Configuration match: No" not in panel
    assert "expected_root_cause_id" not in panel
    assert "ping 192.168.1.1" not in panel


def test_copilot_updates_after_diagnostic(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)

    response = client.post(
        path,
        data={
            "token": token,
            "operation": "diagnostic",
            "action": "check_ip",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303

    panel = get_panel(client, path)

    assert "Diagnostic command: nslookup example.com" in panel
    assert "Diagnostic command: ping 192.168.1.1" not in panel
    assert "Recommendation reason: Matches reported symptom keywords." in panel
    assert "Symptom relevance: 30/40" in panel
    assert "Collected observations: 1" in panel
    assert "Confirmed observations: 0" in panel
    assert "Diagnostic command: ipconfig /all" not in panel

    assert get_panel(client, path) == panel
    assert "16.67%" in client.get(path).text


def test_copilot_completed_diagnostics(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)

    for action in (
        "check_ip",
        "ping_gateway",
        "ping_external",
        "test_dns",
        "test_alternate_dns",
        "compare_configuration",
    ):
        response = client.post(
            path,
            data={
                "token": token,
                "operation": "diagnostic",
                "action": action,
            },
            follow_redirects=False,
        )
        assert response.status_code == 303

    panel = get_panel(client, path)

    assert "No additional diagnostic actions" in panel
    assert "Collected observations: 6" in panel
    assert "Confirmed observations: 0" in panel
    assert "Diagnostic command:" not in panel
    assert "100.0%" in client.get(path).text


def test_dashboard_initial_priority_score(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)
    panel = get_panel(client, path)

    assert "Diagnostic priority score:" in panel
    assert "Evidence gaps: 20/20" in panel
    assert "Information value: 25/30" in panel
    assert "Efficiency: 10/10" in panel


def test_dashboard_passes_completed_history(copilot_session, monkeypatch):
    from byzantine_resolve.copilot import DemoProvider

    captured = []
    original_advise = DemoProvider.advise

    def capture_advise(self, request):
        captured.append(request)
        return original_advise(self, request)

    monkeypatch.setattr(DemoProvider, "advise", capture_advise)

    client, token = copilot_session
    path = start_case(client, token)

    get_panel(client, path)

    assert captured[-1].completed_action_ids == ()

    for action in ("check_ip", "ping_gateway", "ping_external", "test_dns"):
        response = client.post(
            path,
            data={
                "token": token,
                "operation": "diagnostic",
                "action": action,
            },
            follow_redirects=False,
        )
        assert response.status_code == 303

    get_panel(client, path)

    assert captured[-1].completed_action_ids == (
        "check_ip",
        "ping_gateway",
        "ping_external",
        "test_dns",
    )

    available_ids = {action.action_id for action in captured[-1].available_actions}

    assert "test_alternate_dns" in available_ids
    assert not available_ids.intersection(captured[-1].completed_action_ids)


def test_dashboard_renders_structured_recommendation(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)
    panel = get_panel(client, path)

    assert 'class="recommendation-card"' in panel
    assert "RECOMMENDED NEXT ACTION" in panel
    assert 'class="priority-score"' in panel
    assert "Suggested diagnostic command" in panel
    assert "<pre>ipconfig /all</pre>" in panel
    assert 'aria-label="Diagnostic priority score"' in panel


def test_dashboard_renders_scoring_breakdown(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)
    panel = get_panel(client, path)

    assert "Scoring breakdown" in panel
    assert "Symptom relevance:" in panel
    assert "Information value:" in panel
    assert "Evidence gaps:" in panel
    assert "Efficiency:" in panel

    for maximum in (40, 30, 20, 10):
        assert f'<progress max="{maximum}"' in panel


def test_dashboard_renders_ranked_alternatives(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)

    response = client.post(
        path,
        data={
            "token": token,
            "operation": "diagnostic",
            "action": "check_ip",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303

    panel = get_panel(client, path)

    assert "Ranked alternative diagnostics" in panel
    assert 'class="alternative-diagnostic"' in panel
    assert 'aria-label="Alternative diagnostic priority"' in panel


def test_dashboard_preserves_full_advisory_guidance(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)
    panel = get_panel(client, path)

    assert "<details open>" in panel
    assert "<summary>Full advisory guidance</summary>" in panel
    assert "Do not treat this advisory as verified evidence." in panel
    assert "All decisions remain under technician control." in panel


def test_dashboard_recommendations_do_not_confirm_evidence(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)

    for _ in range(3):
        panel = get_panel(client, path)

        assert "Collected observations: 0" in panel
        assert "Confirmed observations: 0" in panel
        assert "Advisory only" in panel

    assert "0.0%" in client.get(path).text


def test_dashboard_hides_recommendations_after_completion(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)

    for action in (
        "check_ip",
        "ping_gateway",
        "ping_external",
        "test_dns",
        "test_alternate_dns",
        "compare_configuration",
    ):
        response = client.post(
            path,
            data={
                "token": token,
                "operation": "diagnostic",
                "action": action,
            },
            follow_redirects=False,
        )
        assert response.status_code == 303

    panel = get_panel(client, path)

    assert 'class="recommendation-card"' not in panel
    assert 'class="alternative-diagnostic"' not in panel
    assert "Ranked alternative diagnostics" not in panel
    assert "No additional diagnostic actions" in panel
    assert "Advisory only" in panel

def test_structured_recommendations_exclude_locked_actions(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)
    panel = get_panel(client, path)

    assert "ping 192.168.1.1" not in panel
    assert "compare_configuration" not in panel
    assert "Compare configuration" not in panel
    assert "Ranked alternative diagnostics" not in panel


def test_structured_recommendations_escape_html(
    copilot_session, monkeypatch
):
    from byzantine_resolve.copilot import AdvisoryResponse, DemoProvider
    from byzantine_resolve.prioritization import DiagnosticCandidate

    payload = "<script>alert(1)</script>"

    def malicious_advice(self, request):
        candidate = DiagnosticCandidate(
            action_id="test_html",
            title=payload,
            command=payload,
            relevance=20,
            information_value=20,
            evidence_gap=20,
            efficiency=10,
        )

        return AdvisoryResponse(
            provider="demo",
            guidance=payload,
            recommendation=candidate,
            alternatives=(candidate,),
            recommendation_reason=payload,
        )

    monkeypatch.setattr(DemoProvider, "advise", malicious_advice)

    client, token = copilot_session
    path = start_case(client, token)
    panel = get_panel(client, path)

    assert payload not in panel
    assert panel.count("&lt;script&gt;alert(1)&lt;/script&gt;") >= 5


def test_dashboard_preserves_content_security_policy(copilot_session):
    client, token = copilot_session
    path = start_case(client, token)

    response = client.get(path)

    assert response.status_code == 200

    policy = response.headers["content-security-policy"]

    assert "default-src 'none'" in policy
    assert "form-action 'self'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "base-uri 'none'" in policy
    assert "script-src" not in policy
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"


def test_recommendation_panel_contains_no_execution_controls(
    copilot_session,
):
    client, token = copilot_session
    path = start_case(client, token)
    panel = get_panel(client, path)

    assert "<script" not in panel.lower()
    assert "<form" not in panel.lower()
    assert "<button" not in panel.lower()
    assert "onclick=" not in panel.lower()
    assert "Advisory only" in panel


def test_structured_recommendations_hide_scenario_answers(
    copilot_session,
):
    client, token = copilot_session
    path = start_case(client, token, mode="professional")
    panel = get_panel(client, path)

    assert "expected_root_cause_id" not in panel
    assert "Configuration match: No" not in panel
    assert "Root cause: Correct" not in panel
    assert "Investigation feedback" not in panel
    assert "Advisory only" in panel


def test_dashboard_authorizes_before_provider_invocation(
    copilot_session, monkeypatch
):
    from byzantine_resolve import advisory_gateway

    events = []
    original_authorize = advisory_gateway.authorize_provider
    original_advise = advisory_gateway.DemoProvider.advise

    def capture_authorization(provider, settings):
        events.append("authorization")
        return original_authorize(provider, settings)

    def capture_provider(self, request):
        events.append("provider")
        return original_advise(self, request)

    monkeypatch.setattr(
        advisory_gateway,
        "authorize_provider",
        capture_authorization,
    )
    monkeypatch.setattr(
        advisory_gateway.DemoProvider,
        "advise",
        capture_provider,
    )

    client, token = copilot_session
    path = start_case(client, token)
    events.clear()

    panel = get_panel(client, path)

    assert events == ["authorization", "provider"]
    assert "Advisory only" in panel


def test_dashboard_uses_centralized_security_settings(
    copilot_session, monkeypatch
):
    from byzantine_resolve import advisory_gateway
    from byzantine_resolve.config import settings

    captured = []
    original_authorize = advisory_gateway.authorize_provider

    def capture_authorization(provider, configuration):
        captured.append((provider, configuration))
        return original_authorize(provider, configuration)

    monkeypatch.setattr(
        advisory_gateway,
        "authorize_provider",
        capture_authorization,
    )

    client, token = copilot_session
    path = start_case(client, token)
    captured.clear()

    get_panel(client, path)

    assert len(captured) == 1
    provider, configuration = captured[0]

    assert provider == "demo"
    assert configuration is settings
    assert configuration.local_only is True
    assert configuration.cloud_ai_enabled is False
    assert configuration.command_execution_enabled is False
    assert configuration.host == "127.0.0.1"


def test_dashboard_authorization_denial_prevents_provider(
    copilot_session, monkeypatch
):
    from unittest.mock import Mock

    from byzantine_resolve import advisory_gateway
    from byzantine_resolve.provider_authorization import (
        ProviderAuthorizationError,
    )

    client, token = copilot_session
    path = start_case(client, token)

    deny = Mock(
        side_effect=ProviderAuthorizationError(
            "Simulated authorization denial."
        )
    )
    provider = Mock()

    monkeypatch.setattr(
        advisory_gateway,
        "authorize_provider",
        deny,
    )
    monkeypatch.setattr(
        advisory_gateway,
        "DemoProvider",
        provider,
    )

    with pytest.raises(ProviderAuthorizationError):
        client.get(path)

    deny.assert_called_once()
    provider.assert_not_called()

    assert client.get("/dashboard").status_code == 200
