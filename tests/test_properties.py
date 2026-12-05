"""Property-based tests for core safety invariants."""

from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from src.batch_processor import process_batch
from src.concurrent_processor import process_batch_concurrent
from src.data_generator import generate_calls
from src.decision import build_audit_result
from src.jsonl_io import ParsedJsonLine
from src.models import Decision, Finding, Severity


@given(confidence=st.floats(allow_nan=False, allow_infinity=False))
def test_confidence_outside_unit_interval_is_rejected(confidence: float) -> None:
    if 0.0 <= confidence <= 1.0:
        return

    with pytest.raises(ValidationError):
        Finding(
            policy_id="SEC-001",
            severity=Severity.CRITICAL,
            message="invalid confidence",
            evidence="generated value",
            confidence=confidence,
        )


@given(
    confidence=st.floats(
        min_value=0.0,
        max_value=1.0,
        allow_nan=False,
        allow_infinity=False,
    ),
    evidence=st.text(min_size=1, max_size=80),
)
def test_critical_finding_is_never_compliant(
    confidence: float,
    evidence: str,
) -> None:
    finding = Finding(
        policy_id="SEC-001",
        severity=Severity.CRITICAL,
        message="generated critical finding",
        evidence=evidence,
        confidence=confidence,
    )

    result = build_audit_result(
        call_id="property-critical",
        policy_version="2026.01",
        findings=[finding],
    )

    assert result.decision is not Decision.COMPLIANT


@given(error=st.text(min_size=1, max_size=80))
def test_any_processing_error_is_never_compliant(error: str) -> None:
    result = build_audit_result(
        call_id="property-error",
        policy_version="2026.01",
        findings=[],
        errors=[error],
    )

    assert result.decision is Decision.INVALID_INPUT
    assert result.decision is not Decision.COMPLIANT


@given(count=st.integers(min_value=1, max_value=30), seed=st.integers())
def test_generated_calls_are_schema_compatible(count: int, seed: int) -> None:
    for payload in generate_calls(count, seed=seed):
        assert payload["call_id"]
        assert payload["policy_version"]


@given(call_id=st.from_regex(r"[a-z0-9-]{1,20}", fullmatch=True))
def test_duplicate_property_holds_for_any_call_id(call_id: str) -> None:
    payload = {
        "call_id": call_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "agent_id": "agent-property",
        "policy_version": "2026.01",
        "transcript": [],
        "actions": [],
    }
    records = [
        ParsedJsonLine(1, payload, None),
        ParsedJsonLine(2, payload, None),
    ]

    summary = process_batch(records)

    assert summary.duplicate_count == 1
    assert summary.processed_count == 1


@given(count=st.integers(min_value=1, max_value=20))
def test_concurrent_and_sequential_results_match_for_generated_calls(
    count: int,
) -> None:
    records = [
        ParsedJsonLine(index + 1, payload, None)
        for index, payload in enumerate(generate_calls(count, seed=100 + count))
    ]

    sequential = process_batch(records)
    concurrent = process_batch_concurrent(records, max_workers=2)

    sequential_view = [
        (result.call_id, result.decision, result.severity, len(result.findings))
        for result in sequential.results
    ]
    concurrent_view = [
        (result.call_id, result.decision, result.severity, len(result.findings))
        for result in concurrent.results
    ]

    assert concurrent_view == sequential_view

