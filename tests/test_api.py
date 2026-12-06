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
    assert response.text.count("ENFORCED") == 4
    assert "Invariant floor" in response.text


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


def _stream_event(
    event_id: str,
    sequence: int,
    event_type: str,
    payload: dict[str, object],
    call_id: str = "api-stream-001",
) -> dict[str, object]:
    return {
        "event_id": event_id,
        "call_id": call_id,
        "type": event_type,
        "sequence": sequence,
        "timestamp": "2026-01-01T00:00:00Z",
        "payload": payload,
    }


def test_streaming_api_processes_events_and_finalizes_audit() -> None:
    create = _request(
        "POST",
        "/stream/sessions",
        json={
            "call_id": "api-stream-001",
            "agent_id": "agent-stream-api",
            "policy_version": "2026.01",
        },
    )
    assert create.status_code == 201

    turn = _request(
        "POST",
        "/stream/sessions/api-stream-001/events",
        json=_stream_event(
            "api-event-1",
            0,
            "turn",
            {"speaker": "agent", "text": "Please tell me your OTP."},
        ),
    )
    assert turn.status_code == 200
    assert turn.json()["disposition"] == "ACCEPTED"

    ended = _request(
        "POST",
        "/stream/sessions/api-stream-001/events",
        json=_stream_event("api-event-2", 1, "call_ended", {}),
    )
    assert ended.status_code == 200
    assert ended.json()["disposition"] == "FINALIZED"
    assert ended.json()["audit_result"]["decision"] == "VIOLATION"


def test_streaming_api_ignores_duplicates_and_rejects_out_of_order_events() -> None:
    _request(
        "POST",
        "/stream/sessions",
        json={
            "call_id": "api-stream-002",
            "agent_id": "agent-stream-api",
            "policy_version": "2026.01",
        },
    )
    event = _stream_event(
        "api-event-duplicate",
        0,
        "turn",
        {"speaker": "agent", "text": "Hello"},
        call_id="api-stream-002",
    )

    assert _request("POST", "/stream/sessions/api-stream-002/events", json=event).status_code == 200
    duplicate = _request("POST", "/stream/sessions/api-stream-002/events", json=event)
    assert duplicate.json()["disposition"] == "DUPLICATE_IGNORED"

    out_of_order = _stream_event(
        "api-event-old",
        0,
        "turn",
        {"speaker": "caller", "text": "Hi"},
        call_id="api-stream-002",
    )
    response = _request("POST", "/stream/sessions/api-stream-002/events", json=out_of_order)
    assert response.status_code == 409

