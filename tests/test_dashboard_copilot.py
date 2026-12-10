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
