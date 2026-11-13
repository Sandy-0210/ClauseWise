"""Step 3.1: the health endpoint, the shared error format, CORS and request ids."""

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import create_app


def test_health_ok(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "version": "0.3.0"}
    assert response.headers["content-type"] == "application/json"


def test_health_reports_503_when_the_database_is_down():
    """Simulate MySQL being unreachable by giving the endpoint a session that always fails."""

    class BrokenSession:
        def execute(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("Can't connect to MySQL server"))

    app = create_app()
    app.dependency_overrides[get_db] = lambda: BrokenSession()
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["database"] == "unavailable"


def test_unknown_address_uses_the_error_format(client: TestClient):
    response = client.get("/api/v1/no-such-thing")
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "NOT_FOUND", "message": "This address doesn't exist in the API.", "details": None}
    }


def test_wrong_method_is_405_with_allow_header(client: TestClient):
    response = client.post("/api/v1/health")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert response.headers["allow"] == "GET"  # tells the caller which methods ARE allowed


def test_unexpected_crash_is_a_safe_500():
    """A bug must not leak a Python traceback (file paths, SQL) to the client."""

    class ExplodingSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("secret internal detail")

    app = create_app()
    app.dependency_overrides[get_db] = lambda: ExplodingSession()
    response = TestClient(app, raise_server_exceptions=False).get("/api/v1/health")
    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "secret internal detail" not in response.text
    assert body["error"]["details"]["request_id"] == response.headers["x-request-id"]


def test_request_id_is_echoed_or_created(client: TestClient):
    assert client.get("/api/v1/health", headers={"X-Request-ID": "abc-123"}).headers["x-request-id"] == "abc-123"
    generated = client.get("/api/v1/health").headers["x-request-id"]
    assert len(generated) == 32
    # Odd input (spaces, too long) is replaced, so it can't be used to inject text into our logs.
    assert client.get("/api/v1/health", headers={"X-Request-ID": "bad id\twith tab"}).headers["x-request-id"] != "bad id\twith tab"


def test_cors_allows_only_the_frontend(client: TestClient):
    preflight = {"Access-Control-Request-Method": "GET"}
    ok = client.options("/api/v1/health", headers={"Origin": "http://localhost:5173", **preflight})
    assert ok.status_code == 200
    assert ok.headers["access-control-allow-origin"] == "http://localhost:5173"
    blocked = client.options("/api/v1/health", headers={"Origin": "https://evil.example", **preflight})
    assert blocked.status_code == 400
    assert "access-control-allow-origin" not in blocked.headers


def test_openapi_document_lists_the_endpoint(client: TestClient):
    spec = client.get("/api/v1/openapi.json").json()
    assert spec["info"]["title"] == "ClauseWise API"
    assert "/api/v1/health" in spec["paths"]
