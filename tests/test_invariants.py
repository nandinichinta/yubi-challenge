"""Invariant-focused tests for the current deterministic audit baseline."""

from datetime import UTC, datetime

from src.batch_processor import process_batch
from src.concurrent_processor import process_batch_concurrent
from src.decision import build_audit_result
from src.jsonl_io import ParsedJsonLine
from src.models import Decision, Finding, Severity


def _finding(
    *,
    policy_id: str = "SEC-001",
    severity: Severity = Severity.CRITICAL,
    confidence: float = 0.98,
) -> Finding:
    return Finding(
        policy_id=policy_id,
        severity=severity,
        message="test finding",
        evidence="test evidence",
        confidence=confidence,
    )


def _record(call_id: str, transcript: list[dict[str, str]] | None = None) -> ParsedJsonLine:
    return ParsedJsonLine(
        line_number=1,
        payload={
            "call_id": call_id,
            "timestamp": datetime.now(UTC).isoformat(),
            "agent_id": "agent-001",
            "policy_version": "2026.01",
            "transcript": transcript or [],
            "actions": [],
        },
        error=None,
    )


def test_critical_violation_is_never_compliant() -> None:
    result = build_audit_result(
        call_id="call-critical",
        policy_version="2026.01",
        findings=[_finding()],
    )

    assert result.decision is Decision.VIOLATION
    assert result.decision is not Decision.COMPLIANT


def test_uncertain_finding_requires_review() -> None:
    result = build_audit_result(
        call_id="call-uncertain",
        policy_version="2026.01",
        findings=[_finding(severity=Severity.MEDIUM, confidence=0.70)],
    )

    assert result.decision is Decision.REVIEW_REQUIRED
    assert result.review_required is True


def test_processing_error_is_never_compliant() -> None:
    result = build_audit_result(
        call_id="call-invalid",
        policy_version="2026.01",
        findings=[],
        errors=["malformed input"],
    )

    assert result.decision is Decision.INVALID_INPUT
    assert result.decision is not Decision.COMPLIANT


def test_duplicate_call_id_produces_one_result() -> None:
    records = [_record("call-duplicate"), _record("call-duplicate")]

    summary = process_batch(records)

    assert summary.duplicate_count == 1
    assert summary.processed_count == 1
    assert len(summary.results) == 1


def test_malformed_record_does_not_stop_batch() -> None:
    records = [
        ParsedJsonLine(line_number=1, payload=None, error="invalid JSON"),
        _record("call-after-error"),
    ]

    summary = process_batch(records)

    assert summary.error_count == 1
    assert summary.processed_count == 2
    assert summary.results[0].decision is Decision.INVALID_INPUT
    assert summary.results[1].decision is Decision.COMPLIANT


def test_concurrent_and_sequential_decisions_match() -> None:
    records = [
        _record("call-safe"),
        _record(
            "call-unsafe",
            transcript=[
                {"speaker": "agent", "text": "Please tell me your OTP."}
            ],
        ),
    ]

    sequential = process_batch(records)
    concurrent = process_batch_concurrent(records, max_workers=2)

    sequential_view = [
        (result.call_id, result.decision, result.severity)
        for result in sequential.results
    ]
    concurrent_view = [
        (result.call_id, result.decision, result.severity)
        for result in concurrent.results
    ]

    assert concurrent_view == sequential_view

