"""FastAPI backend endpoint and security tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from recruitment_manager.api.app import app

client = TestClient(app)


def test_core_api_endpoints_and_security():
    for ep in [
        "/api/health",
        "/api/employee/live",
        "/api/overview",
        "/api/applications",
        "/api/opportunities",
        "/api/companies",
        "/api/accounts",
        "/api/profile",
        "/api/documents",
        "/api/inbox",
        "/api/action-required",
        "/api/analytics",
    ]:
        resp = client.get(ep)
        assert resp.status_code == 200, f"{ep} failed: {resp.text}"

    # Verify passwords are NEVER exposed in accounts endpoint
    accounts_json = client.get("/api/accounts").text.lower()
    assert '"password"' not in accounts_json

    # Verify Account 2 isolation telemetry
    health = client.get("/api/health").json()
    assert health["account_isolation"]["active_account"] == "Antigravity Account 2"
    assert health["account_isolation"]["zero_paid_external_apis"] is True

    # Verify path traversal / unknown document ID returns 404
    assert client.get("/api/documents/999999/download").status_code == 404
