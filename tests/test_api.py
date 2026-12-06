"""HTTP integration tests for the optional FastAPI interface."""

import anyio
import httpx

from src.api import app


def _request(
    method: str,
    path: str,
    *,
    json: dict[str, object] | None = None,
) -> httpx.Response:
    """Send one in-process HTTP request through the ASGI application."""

    async def send_request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://testserver",
        ) as client:
            return await client.request(method, path, json=json)

    return anyio.run(send_request)


def _payload() -> dict[str, object]:
    return {
        "call_id": "api-call-001",
        "timestamp": "2026-01-01T00:00:00Z",
        "agent_id": "agent-api",
        "policy_version": "2026.01",
        "transcript": [
            {"speaker": "agent", "text": "Please tell me your OTP."}
        ],
        "actions": [],
    }


def test_health_endpoint() -> None:
    response = _request("GET", "/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_dashboard_endpoint_serves_audit_console() -> None:
    response = _request("GET", "/dashboard")

    assert response.status_code == 200
    assert "AI Voice-Agent Safety Audit" in response.text
    assert "Run safety audit" in response.text


def test_audit_endpoint_returns_structured_violation() -> None:
    response = _request("POST", "/audit", json=_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["decision"] == "VIOLATION"
    assert body["severity"] == "CRITICAL"
    assert body["findings"][0]["policy_id"] == "SEC-001"


def test_audit_endpoint_rejects_malformed_request() -> None:
    malformed = _payload()
    malformed["transcript"] = [{"speaker": "system", "text": "unexpected"}]

    response = _request("POST", "/audit", json=malformed)

    assert response.status_code == 422

