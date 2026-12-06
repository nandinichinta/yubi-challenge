"""Tests for tamper-evident audit-result chaining."""

import json
from datetime import UTC, datetime

import pytest

from src.evidence_chain import (
    EvidenceChainError,
    build_chain,
    verify_chain,
    write_evidence_chain,
)
from src.models import AuditResult, Decision, Severity


def _result(call_id: str, decision: Decision = Decision.COMPLIANT) -> AuditResult:
    return AuditResult(
        call_id=call_id,
        decision=decision,
        severity=Severity.LOW,
        confidence=0.99,
        policy_version="2026.01",
        findings=[],
        review_required=False,
        errors=[],
        audit_timestamp=datetime(2026, 1, 1, tzinfo=UTC),
    )


def test_chain_is_reproducible_and_verifiable(tmp_path) -> None:
    path = tmp_path / "chain.jsonl"
    results = [_result("call-1"), _result("call-2")]

    first = build_chain(results)
    second = build_chain(results)
    write_evidence_chain(path, results)

    assert first == second
    assert verify_chain(path) == 2


def test_modified_audit_result_is_detected(tmp_path) -> None:
    path = tmp_path / "chain.jsonl"
    write_evidence_chain(path, [_result("call-1")])
    record = json.loads(path.read_text(encoding="utf-8"))
    record["audit_result"]["decision"] = "VIOLATION"
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    with pytest.raises(EvidenceChainError, match="hash"):
        verify_chain(path)


def test_reordered_records_are_detected(tmp_path) -> None:
    path = tmp_path / "chain.jsonl"
    write_evidence_chain(path, [_result("call-1"), _result("call-2")])
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(reversed(lines)) + "\n", encoding="utf-8")

    with pytest.raises(EvidenceChainError, match="sequence|link"):
        verify_chain(path)


def test_missing_record_is_detected(tmp_path) -> None:
    path = tmp_path / "chain.jsonl"
    write_evidence_chain(path, [_result("call-1"), _result("call-2")])
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text(lines[1] + "\n", encoding="utf-8")

    with pytest.raises(EvidenceChainError, match="sequence|link"):
        verify_chain(path)
