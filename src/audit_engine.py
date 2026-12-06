"""Orchestration for auditing one validated call record."""

from .action_rules import detect_action_findings
from .decision import build_audit_result
from .models import AuditResult, CallRecord
from .policies import PolicyCatalog
from .transcript_rules import detect_transcript_findings


def audit_call(
    call: CallRecord,
    policy_catalog: PolicyCatalog | None = None,
) -> AuditResult:
    """Audit one validated call using all deterministic baseline detectors."""

    transcript_findings = detect_transcript_findings(call.transcript, policy_catalog)
    action_findings = detect_action_findings(call.actions, policy_catalog)
    findings = transcript_findings + action_findings

    return build_audit_result(
        call_id=call.call_id,
        policy_version=call.policy_version,
        findings=findings,
    )

