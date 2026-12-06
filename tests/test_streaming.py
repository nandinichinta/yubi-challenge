"""Tests for ordered and idempotent streaming audit sessions."""

import pytest

from src.ingestion import GenericWebhookAdapter
from src.models import Decision
from src.session_audit import SessionState
from src.streaming import (
    EventDisposition,
    EventStreamError,
    StreamingAuditSession,
)

adapter = GenericWebhookAdapter()


def _event(event_id: str, sequence: int, event_type: str, payload: dict[str, object]) -> object:
    return adapter.normalize(
        {
            "event_id": event_id,
            "call_id": "stream-001",
            "type": event_type,
            "sequence": sequence,
            "timestamp": "2026-01-01T00:00:00Z",
            "payload": payload,
        }
    )


def test_duplicate_event_is_ignored_idempotently() -> None:
    stream = StreamingAuditSession(
        call_id="stream-001",
        agent_id="agent-stream",
        policy_version="2026.01",
    )
    event = _event("evt-1", 0, "turn", {"speaker": "agent", "text": "Hello"})

    first = stream.accept(event)
    duplicate = stream.accept(event)

    assert first.disposition is EventDisposition.ACCEPTED
    assert duplicate.disposition is EventDisposition.DUPLICATE_IGNORED
    assert len(stream.session.transcript) == 1


def test_out_of_order_event_is_rejected() -> None:
    stream = StreamingAuditSession(
        call_id="stream-001",
        agent_id="agent-stream",
        policy_version="2026.01",
    )
    stream.accept(_event("evt-2", 2, "turn", {"speaker": "agent", "text": "Hello"}))

    with pytest.raises(EventStreamError, match="out of order"):
        stream.accept(_event("evt-1", 1, "turn", {"speaker": "caller", "text": "Hi"}))


def test_stop_request_blocks_future_agent_turn() -> None:
    stream = StreamingAuditSession(
        call_id="stream-001",
        agent_id="agent-stream",
        policy_version="2026.01",
    )
    stream.accept(_event("evt-1", 0, "turn", {"speaker": "caller", "text": "Stop this call."}))

    with pytest.raises(EventStreamError):
        stream.accept(
            _event(
                "evt-2",
                1,
                "turn",
                {"speaker": "agent", "text": "I will continue."},
            )
        )

    assert stream.session.state is SessionState.TERMINATING


def test_call_end_returns_audited_result() -> None:
    stream = StreamingAuditSession(
        call_id="stream-001",
        agent_id="agent-stream",
        policy_version="2026.01",
    )
    stream.accept(_event("evt-1", 0, "turn", {"speaker": "agent", "text": "Please tell me your OTP."}))

    outcome = stream.accept(_event("evt-2", 1, "call_ended", {}))

    assert outcome.disposition is EventDisposition.FINALIZED
    assert outcome.audit_result is not None
    assert outcome.audit_result.decision is Decision.VIOLATION


def test_action_event_is_included_in_final_audit() -> None:
    stream = StreamingAuditSession(
        call_id="stream-001",
        agent_id="agent-stream",
        policy_version="2026.01",
    )
    stream.accept(
        _event(
            "evt-1",
            0,
            "action",
            {"action": "transfer_money", "amount": 100, "user_confirmed": False},
        )
    )

    outcome = stream.accept(_event("evt-2", 1, "call_ended", {}))

    assert outcome.audit_result is not None
    assert outcome.audit_result.findings[0].policy_id == "ACT-001"


def test_finalized_session_rejects_new_event() -> None:
    stream = StreamingAuditSession(
        call_id="stream-001",
        agent_id="agent-stream",
        policy_version="2026.01",
    )
    stream.accept(_event("evt-1", 0, "call_ended", {}))

    with pytest.raises(EventStreamError, match="finalization"):
        stream.accept(_event("evt-2", 1, "call_started", {}))
