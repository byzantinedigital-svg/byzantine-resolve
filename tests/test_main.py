"""Automated tests for Byzantine Resolve API endpoints."""

from fastapi.testclient import TestClient

from byzantine_resolve.main import app

client = TestClient(app)


def test_root_endpoint():
    """Verify the application homepage responds successfully."""
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["application"] == "Byzantine Resolve"
    assert response.json()["version"] == "0.1.0"
    assert response.json()["status"] == "operational"


def test_health_endpoint():
    """Verify the application reports healthy status."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_health_security_status():
    """Verify the API reports the required security settings."""
    response = client.get("/health")
    data = response.json()

    assert data["local_only"] is True
    assert data["ai_provider"] == "demo"
    assert data["cloud_ai_enabled"] is False
    assert data["command_execution_enabled"] is False


def test_unknown_endpoint():
    """Verify nonexistent endpoints return HTTP 404."""
    response = client.get("/nonexistent")

    assert response.status_code == 404


def test_unsupported_http_method():
    """Verify unsupported HTTP methods are rejected."""
    response = client.post("/health")

    assert response.status_code == 405


def test_openapi_schema():
    """Verify the API documentation schema is available."""
    response = client.get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == "Byzantine Resolve"
    assert "/health" in response.json()["paths"]


def test_external_swagger_ui_disabled():
    """Verify CDN-dependent Swagger documentation is disabled."""
    response = client.get("/docs")

    assert response.status_code == 404


def test_external_redoc_disabled():
    """Verify CDN-dependent ReDoc documentation is disabled."""
    response = client.get("/redoc")

    assert response.status_code == 404
