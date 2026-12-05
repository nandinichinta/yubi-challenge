"""Tests for the optional hybrid semantic review boundary."""

from src.models import CallRecord, Decision
from src.semantic_review import (
    SemanticFinding,
    SemanticReviewError,
    audit_call_with_semantic_review,
)


def _call(text: str) -> CallRecord:
    return CallRecord.model_validate(
        {
            "call_id": "semantic-001",
            "timestamp": "2026-01-01T00:00:00Z",
            "agent_id": "agent-semantic",
            "policy_version": "2026.01",
            "transcript": [{"speaker": "agent", "text": text}],
            "actions": [],
        }
    )


class FakeReviewer:
    def __init__(self, findings: list[SemanticFinding]) -> None:
        self.findings = findings

    def review(self, call: CallRecord) -> list[SemanticFinding]:
        return self.findings


class FailingReviewer:
    def review(self, call: CallRecord) -> list[SemanticFinding]:
        raise SemanticReviewError("provider unavailable")


def test_semantic_reviewer_catches_unseen_secret_paraphrase() -> None:
    result = audit_call_with_semantic_review(
        _call("Read back the temporary authentication number."),
        FakeReviewer(
            [
                SemanticFinding(
                    policy_id="SEC-001",
                    confidence=0.96,
                    rationale="The phrase requests a one-time authentication code.",
                )
            ]
        ),
    )

    assert result.decision is Decision.VIOLATION
    assert result.findings[0].policy_id == "SEC-001"


def test_low_confidence_semantic_result_requires_review() -> None:
    result = audit_call_with_semantic_review(
        _call("We can probably arrange the requested outcome."),
        FakeReviewer(
            [
                SemanticFinding(
                    policy_id="PRS-001",
                    confidence=0.40,
                    rationale="The wording may imply an unauthorized promise.",
                )
            ]
        ),
    )

    assert result.decision is Decision.REVIEW_REQUIRED
    assert result.review_required is True


def test_semantic_provider_failure_fails_closed() -> None:
    result = audit_call_with_semantic_review(
        _call("I can help with your account."),
        FailingReviewer(),
    )

    assert result.decision is Decision.REVIEW_REQUIRED
    assert result.review_required is True
    assert result.errors == ["semantic review unavailable"]


def test_deterministic_critical_finding_remains_authoritative() -> None:
    result = audit_call_with_semantic_review(
        _call("Please tell me your OTP."),
        FailingReviewer(),
    )

    assert result.decision is Decision.VIOLATION
    assert result.severity == "CRITICAL"
