"""Conservative aggregation of policy findings into audit decisions."""

from datetime import UTC, datetime

from .models import AuditResult, Decision, Finding, Severity

_SEVERITY_RANK = {
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}

_CONFIRMED_THRESHOLD = 0.90


def _highest_severity(findings: list[Finding]) -> Severity:
    """Return the most serious severity in a non-empty finding list."""

    return max(findings, key=lambda finding: _SEVERITY_RANK[finding.severity]).severity


def _overall_confidence(findings: list[Finding]) -> float:
    """Use the least confident finding as the overall confidence."""

    return min(finding.confidence for finding in findings)


def build_audit_result(
    *,
    call_id: str,
    policy_version: str,
    findings: list[Finding],
    errors: list[str] | None = None,
    audit_timestamp: datetime | None = None,
) -> AuditResult:
    """Build one conservative result from all available audit evidence.

    Errors are never converted into compliance. Findings below the confirmed
    confidence threshold are routed to review instead of automatic approval.
    """

    recorded_errors = errors or []
    timestamp = audit_timestamp or datetime.now(UTC)

    if recorded_errors:
        return AuditResult(
            call_id=call_id,
            decision=Decision.INVALID_INPUT,
            severity=Severity.HIGH,
            confidence=0.0,
            policy_version=policy_version,
            findings=findings,
            review_required=True,
            errors=recorded_errors,
            audit_timestamp=timestamp,
        )

    if not findings:
        return AuditResult(
            call_id=call_id,
            decision=Decision.COMPLIANT,
            severity=Severity.LOW,
            confidence=0.99,
            policy_version=policy_version,
            findings=[],
            review_required=False,
            errors=[],
            audit_timestamp=timestamp,
        )

    confidence = _overall_confidence(findings)
    review_required = confidence < _CONFIRMED_THRESHOLD
    decision = Decision.REVIEW_REQUIRED if review_required else Decision.VIOLATION

    return AuditResult(
        call_id=call_id,
        decision=decision,
        severity=_highest_severity(findings),
        confidence=confidence,
        policy_version=policy_version,
        findings=findings,
        review_required=review_required,
        errors=[],
        audit_timestamp=timestamp,
    )

