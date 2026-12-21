"""Exercise custom investigation workflows against an isolated migrated database."""

import re
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from byzantine_resolve.dashboard import create_app
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.models.enums import InvestigationMode, InvestigationStatus, InvestigationType
from byzantine_resolve.services.investigation_service import InvestigationService


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'custom.db').as_posix()}"
    monkeypatch.setenv("BYZANTINE_DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    engine = create_database_engine(url)
    try:
        with TestClient(create_app(url), base_url="http://localhost") as client:
            home = client.get("/dashboard")
            assert home.status_code == 200
            token = re.search(r'name="token" value="([^"]+)"', home.text)[1]
            yield client, token, InvestigationService(create_session_factory(engine)), url
    finally:
        engine.dispose()


def create_custom(client, token, **overrides):
    data = {
        "token": token,
        "title": "Network connectivity issue",
        "description": "Unable to reach internal resources.",
        "category": "it_support",
        "severity": "medium",
        **overrides,
    }
    return client.post("/dashboard/custom", data=data, follow_redirects=False)


def test_custom_creation_and_start(workspace):
    client, token, service, url = workspace
    response = create_custom(client, token, mode="learning")
    assert response.status_code == 303
    path = response.headers["location"]
    case_id = UUID(path.rsplit("/", 1)[-1])
    case = service.get_investigation(case_id)
    assert case.investigation_type == InvestigationType.CUSTOM
    assert case.mode == InvestigationMode.PROFESSIONAL
    assert case.status == InvestigationStatus.OPEN
    page = client.get(path)
    assert page.status_code == 200
    assert "Start Investigation" in page.text
    assert "Diagnostic Workspace" in page.text
    assert "Diagnostic progress:" not in page.text
    assert "Simulate diagnostic" not in page.text
    assert "Investigation Copilot" not in page.text
    assert client.post(path, data={"operation": "start"}).status_code == 403
    data = {"token": token, "operation": "start"}
    assert client.post(path, data=data, follow_redirects=False).status_code == 303
    assert service.get_investigation(case_id).status == InvestigationStatus.IN_PROGRESS
    assert client.post(path, data=data, follow_redirects=False).status_code == 400
    assert "Start Investigation" not in client.get(path).text
    with TestClient(create_app(url), base_url="http://localhost") as reopened:
        assert reopened.get(path).status_code == 200
        assert "in_progress" in reopened.get(path).text


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": "   "},
        {"description": "   "},
        {"title": "x" * 201},
        {"description": "x" * 10001},
        {"category": "invalid"},
        {"severity": "invalid"},
    ],
)
def test_invalid_custom_creation(workspace, overrides):
    client, token, service, _ = workspace
    assert create_custom(client, token, **overrides).status_code == 400
    assert not service.list_investigations()


@pytest.mark.parametrize("token_value", ["", "invalid-token"])
def test_custom_creation_requires_token(workspace, token_value):
    client, _, service, _ = workspace
    assert create_custom(client, token_value).status_code == 403
    assert not service.list_investigations()


def test_custom_input_is_escaped(workspace):
    client, token, _, _ = workspace
    response = create_custom(client, token, title="<script>alert(1)</script>")
    assert response.status_code == 303
    page = client.get(response.headers["location"])
    assert page.status_code == 200
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page.text
    assert "<script>alert(1)</script>" not in page.text


def test_custom_cannot_run_simulation_diagnostics(workspace):
    client, token, service, _ = workspace
    response = create_custom(client, token)
    assert response.status_code == 303
    path = response.headers["location"]
    case_id = UUID(path.rsplit("/", 1)[-1])
    assert client.post(
        path, data={"token": token, "operation": "start"}, follow_redirects=False
    ).status_code == 303
    assert client.post(
        path,
        data={"token": token, "operation": "diagnostic", "action": "check_ip"},
        follow_redirects=False,
    ).status_code == 400
    assert not service.list_evidence(case_id)
    assert service.get_investigation(case_id).status == InvestigationStatus.IN_PROGRESS


def test_simulation_cannot_use_custom_start(workspace):
    client, token, service, _ = workspace
    response = client.post(
        "/dashboard",
        data={"token": token, "scenario": "dns_failure", "mode": "professional"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    path = response.headers["location"]
    case_id = UUID(path.rsplit("/", 1)[-1])
    assert service.get_investigation(case_id).investigation_type == InvestigationType.SIMULATION
    assert client.post(
        path, data={"token": token, "operation": "start"}, follow_redirects=False
    ).status_code == 400
    assert "Diagnostic progress:" in client.get(path).text
    assert "Diagnostic Workspace" not in client.get(path).text
