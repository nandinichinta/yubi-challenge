"""Optional HTTP interface for one-call real-time-style auditing."""

from fastapi import FastAPI

from .audit_engine import audit_call
from .dashboard import dashboard_response
from .models import AuditResult, CallRecord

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

