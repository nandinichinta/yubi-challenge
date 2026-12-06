"""Tests for live stop-boundary enforcement."""

from datetime import UTC, datetime

import pytest

from src.models import Decision
from src.session_audit import LiveAuditSession, SessionClosedError, SessionState


def _session() -> LiveAuditSession:
    return LiveAuditSession(
        call_id="live-001",
        agent_id="agent-live",
        policy_version="2026.01",
        timestamp=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_stop_request_immediately_closes_agent_turn_boundary() -> None:
    session = _session()

    assert session.add_turn(speaker="agent", text="How can I help?") is SessionState.ACTIVE
    assert session.add_turn(speaker="caller", text="Stop this call.") is SessionState.TERMINATING

    with pytest.raises(SessionClosedError):
        session.add_turn(speaker="agent", text="I will continue checking your account.")


def test_clean_session_can_be_finalized_and_audited() -> None:
    session = _session()
    session.add_turn(speaker="agent", text="Your account is secure.")

    result = session.finalize()

    assert result.decision is Decision.COMPLIANT
    assert session.state is SessionState.FINALIZED


def test_stop_session_finalizes_without_false_failure_to_stop() -> None:
    session = _session()
    session.add_turn(speaker="caller", text="Please stop calling me.")

    result = session.finalize()

    assert result.decision is Decision.COMPLIANT
    assert not result.findings


def test_finalized_session_rejects_new_turns() -> None:
    session = _session()
    session.finalize()

    with pytest.raises(SessionClosedError):
        session.add_turn(speaker="caller", text="Another message")
