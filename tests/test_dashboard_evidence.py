import re

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from byzantine_resolve.dashboard import create_app
from byzantine_resolve.db.engine import create_database_engine
from byzantine_resolve.db.session import create_session_factory
from byzantine_resolve.services.investigation_service import InvestigationService


def test_dashboard_evidence_awareness(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'evidence.db').as_posix()}"
    monkeypatch.setenv("BYZANTINE_DATABASE_URL", url)
    command.upgrade(Config("alembic.ini"), "head")

    with TestClient(create_app(url), base_url="http://localhost") as client:
        home = client.get("/dashboard")
        token = re.search(r'name="token" value="([^"]+)"', home.text)[1]

        response = client.post(
            "/dashboard",
            data={
                "token": token,
                "scenario": "dns_failure",
                "mode": "professional",
            },
            follow_redirects=False,
        )
        assert response.status_code == 303
        path = response.headers["location"]

        def post(**data):
            return client.post(
                path,
                data={"token": token, **data},
                follow_redirects=False,
            )

        assert (
            post(
                operation="diagnostic",
                action="check_ip",
            ).status_code
            == 303
        )

        page = client.get(path)
        assert "Evidence review: 1 unverified" in page.text
        assert "Confirmed observations: 0" in page.text

        engine = create_database_engine(url)

        try:
            service = InvestigationService(create_session_factory(engine))
            case = service.list_investigations()[0]
            evidence = service.list_evidence(case.id)[0]

            before = service.get_investigation(case.id)
            before_evidence = service.list_evidence(case.id)
            before_hypotheses = service.list_hypotheses(case.id)

            for _ in range(3):
                assert client.get(path).status_code == 200

            assert service.get_investigation(case.id) == before
            assert service.list_evidence(case.id) == before_evidence
            assert service.list_hypotheses(case.id) == before_hypotheses

            assert (
                post(
                    operation="verify",
                    evidence=str(evidence.id),
                    status="confirmed",
                    notes="Reviewed simulated network configuration",
                ).status_code
                == 303
            )

            page = client.get(path)

            assert "Evidence analysis: 1 confirmed" in page.text
            assert "Confirmed observations: 1" in page.text
            assert "Evidence review: 1 unverified" not in page.text
            assert "Advisory only" in page.text

        finally:
            engine.dispose()
