"""HTTP interface for batch, dashboard and streaming safety auditing."""

from threading import RLock
from typing import Any

from fastapi import FastAPI, HTTPException, status

from .audit_engine import audit_call
from .dashboard import dashboard_response
from .ingestion import EventNormalizationError
from .models import AuditResult, CallRecord, StrictModel
from .provider_adapters import ProviderAdapterRegistry
from .streaming import EventStreamError, StreamingAuditSession


class StreamSessionRequest(StrictModel):
    """Metadata needed to create one in-memory streaming session."""

    call_id: str
    agent_id: str
    policy_version: str


_stream_sessions: dict[str, StreamingAuditSession] = {}
_stream_lock = RLock()
_provider_adapters = ProviderAdapterRegistry()

app = FastAPI(
    title="AI Voice Agent Safety Auditor",
    version="2026.01",
    description="Audits one validated voice-agent call at a time.",
)


@app.get("/health")
def health() -> dict[str, str]:
    """Return a simple liveness response."""

    return {"status": "ok"}


@app.get("/dashboard", include_in_schema=False)
def dashboard_endpoint():
    """Serve the dependency-free browser audit console."""

    return dashboard_response()


@app.post("/audit", response_model=AuditResult)
def audit_endpoint(call: CallRecord) -> AuditResult:
    """Audit one validated call and return its structured result."""

    return audit_call(call)


@app.post("/stream/sessions", status_code=status.HTTP_201_CREATED)
def create_stream_session(request: StreamSessionRequest) -> dict[str, str | int]:
    """Create one in-memory streaming session."""

    with _stream_lock:
        if request.call_id in _stream_sessions:
            raise HTTPException(status_code=409, detail="session already exists")
        _stream_sessions[request.call_id] = StreamingAuditSession(
            call_id=request.call_id,
            agent_id=request.agent_id,
            policy_version=request.policy_version,
        )
    return {
        "call_id": request.call_id,
        "state": "ACTIVE",
        "last_sequence": -1,
    }


@app.get("/stream/sessions/{call_id}")
def stream_session_status(call_id: str) -> dict[str, Any]:
    """Return the current state of one streaming session."""

    with _stream_lock:
        session = _stream_sessions.get(call_id)
        if session is None:
            raise HTTPException(status_code=404, detail="session not found")
        return {
            "call_id": call_id,
            "provider": session.provider,
            "state": session.session.state,
            "last_sequence": session.last_sequence,
        }


@app.post("/stream/sessions/{call_id}/events")
def ingest_stream_event(call_id: str, raw_event: dict[str, Any]) -> dict[str, Any]:
    """Normalize and process one provider event."""

    with _stream_lock:
        session = _stream_sessions.get(call_id)
        if session is None:
            raise HTTPException(status_code=404, detail="session not found")
        try:
            event = _provider_adapters.normalize(raw_event)
            outcome = session.accept(event)
        except EventNormalizationError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except EventStreamError as error:
            raise HTTPException(status_code=409, detail=str(error)) from error

    return {
        "call_id": call_id,
        "disposition": outcome.disposition,
        "state": outcome.state,
        "last_sequence": session.last_sequence,
        "audit_result": (
            outcome.audit_result.model_dump(mode="json")
            if outcome.audit_result is not None
            else None
        ),
    }

