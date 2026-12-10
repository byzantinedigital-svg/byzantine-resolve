"""Exercise the local dashboard against a migrated SQLite database."""

import re

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from byzantine_resolve.dashboard import create_app
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.services.investigation_service import InvestigationService


def test_dashboard_workflow(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'dashboard.db').as_posix()}"
    monkeypatch.setenv("BYZANTINE_DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(create_app(url), base_url="http://localhost") as client:
        home = client.get("/dashboard")
        assert home.status_code == 200
        token = re.search(r'name="token" value="([^"]+)"', home.text)[1]
        assert client.post("/dashboard", data={"scenario": "dns_failure"}).status_code == 403
        assert client.get("/dashboard", headers={"host": "evil.example"}).status_code == 400
        response = client.post(
            "/dashboard",
            data={"token": token, "scenario": "dns_failure", "mode": "professional"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        path = response.headers["location"]
        page = client.get(path)
        assert "ipconfig /all" in page.text
        assert "Configuration match: No" not in page.text
        assert "expected_root_cause_id" not in page.text

        def post(**data):
            return client.post(path, data={"token": token, **data}, follow_redirects=False)

        assert post(operation="diagnostic", action="compare_configuration").status_code == 400
        for action in (
            "check_ip",
            "ping_gateway",
            "ping_external",
            "test_dns",
            "test_alternate_dns",
            "compare_configuration",
        ):
            assert post(operation="diagnostic", action=action).status_code == 303
        assert post(operation="diagnostic", action="check_ip").status_code == 400
        assert "100.0%" in client.get(path).text
        assert "Learning notes" not in client.get(path).text
        assert "Investigation feedback" not in client.get(path).text
        engine = create_database_engine(url)
        try:
            service = InvestigationService(create_session_factory(engine))
            case = service.list_investigations()[0]
            evidence = service.list_evidence(case.id)[-1]
            hypothesis = next(
                h
                for h in service.list_hypotheses(case.id)
                if h.title == "Incorrect DNS server configuration"
            )
            assert (
                post(
                    operation="associate",
                    hypothesis=str(hypothesis.id),
                    evidence=str(evidence.id),
                    relationship="support",
                ).status_code
                == 400
            )
            assert (
                post(
                    operation="verify",
                    evidence=str(evidence.id),
                    status="confirmed",
                    notes="Reviewed simulated configuration mismatch",
                ).status_code
                == 303
            )
            assert (
                post(
                    operation="associate",
                    hypothesis=str(hypothesis.id),
                    evidence=str(evidence.id),
                    relationship="support",
                ).status_code
                == 303
            )
            assert (
                post(
                    operation="hypothesis",
                    hypothesis=str(hypothesis.id),
                    status="confirmed",
                    notes="Configuration mismatch",
                ).status_code
                == 303
            )
            assert (
                post(
                    operation="resolve",
                    hypothesis=str(hypothesis.id),
                    notes="<script>not a real repair</script>",
                ).status_code
                == 303
            )
            assert "&lt;script&gt;" in client.get(path).text
            assert "Root cause: Correct" in client.get(path).text
            assert "Investigation Copilot" not in client.get(path).text
            assert "Expected evidence links recorded: 1 / 10" in client.get(path).text
            assert post(operation="close").status_code == 303
        finally:
            engine.dispose()
    with TestClient(create_app(url), base_url="http://localhost") as client:
        assert "closed" in client.get(path).text
        assert "Investigation Copilot" not in client.get(path).text
        assert "100.0%" in client.get(path).text
