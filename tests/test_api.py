import importlib
from uuid import UUID

import pytest
from app.core.config import Settings, get_settings
from app.main import create_app
from fastapi import Query
from fastapi.testclient import TestClient


def test_application_import():
    assert importlib.import_module("app.main").app.title == "CourseForge AI API"


def test_health_without_database(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "courseforge-api",
        "version": "0.1.0",
        "scope": "process",
    }
    UUID(response.headers["X-Request-ID"])
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_system_info_contains_only_safe_metadata(client):
    response = client.get("/api/v1/system/info")
    assert response.status_code == 200
    assert response.json() == {
        "name": "CourseForge AI",
        "version": "0.1.0",
        "api_version": "v1",
        "schema_version": "1.0",
        "environment": "test",
        "capabilities": {"persistence": True, "orchestration": False, "execution": False},
    }


def test_openapi_and_docs(client):
    schema = client.get("/api/v1/openapi.json").json()
    assert schema["info"]["version"] == "0.1.0"
    assert {"/api/v1/health", "/api/v1/system/info", "/api/v1/ready"}.issubset(schema["paths"])
    assert {"/api/v1/courses", "/api/v1/courses/stats"}.issubset(schema["paths"])
    assert "ErrorResponse" in schema["components"]["schemas"]
    assert client.get("/api/v1/docs").status_code == 200


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_allowed_cors(client, origin):
    response = client.get("/api/v1/health", headers={"Origin": origin})
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers


def test_disallowed_cors(client):
    response = client.get("/api/v1/health", headers={"Origin": "https://untrusted.example"})
    assert "access-control-allow-origin" not in response.headers


def test_preflight(client):
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "PATCH" in response.headers["access-control-allow-methods"]


def test_database_endpoints_return_safe_unavailable_errors(monkeypatch):
    from app.db import get_engine

    monkeypatch.delenv("CF_DATABASE_URL", raising=False)
    get_settings.cache_clear()
    get_engine.cache_clear()
    app = create_app(Settings(_env_file=None, environment="test", database_url=None))
    with TestClient(app, raise_server_exceptions=False) as client:
        for path in ("/api/v1/ready", "/api/v1/courses"):
            response = client.get(path)
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "database_unavailable"
            assert "Database is unavailable" in response.text


@pytest.mark.parametrize(
    "path,method,status", [("/missing", "get", 404), ("/api/v1/health", "post", 405)]
)
def test_http_errors(client, path, method, status):
    response = getattr(client, method)(path)
    assert response.status_code == status
    body = response.json()["error"]
    assert body["code"] == f"http_{status}"
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_validation_and_internal_errors_are_redacted():
    app = create_app(Settings(_env_file=None, environment="test"))

    @app.get("/validation-test")
    def validation_test(value: int = Query()):
        return value

    @app.get("/failure-test")
    def failure_test():
        raise RuntimeError("private-connection-password")

    with TestClient(app, raise_server_exceptions=False) as client:
        invalid = client.get("/validation-test?value=private-input")
        assert invalid.status_code == 422
        assert invalid.json()["error"]["code"] == "validation_error"
        assert "private-input" not in invalid.text
        failed = client.get("/failure-test", headers={"Origin": "http://localhost:5173"})
        assert failed.status_code == 500
        assert failed.json()["error"]["code"] == "internal_error"
        assert "private-connection-password" not in failed.text
        assert failed.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_structured_request_logs_do_not_echo_input(client, caplog):
    import logging

    caplog.set_level(logging.INFO, logger="courseforge.http")
    client.get("/api/v1/health?secret=private-query", headers={"X-Request-ID": "private-header"})
    record = caplog.records[-1]
    assert record.getMessage() == "request_completed"
    assert record.status == 200
    UUID(record.request_id)
    assert not hasattr(record, "private-query")
    assert not hasattr(record, "private-header")
