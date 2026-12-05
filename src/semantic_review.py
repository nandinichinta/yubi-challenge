"""Optional semantic review layer for ambiguous transcripts.

Deterministic findings remain authoritative. This module only adds structured
semantic evidence and fails closed when the optional provider is unavailable.
"""

from dataclasses import dataclass
from typing import Protocol

import httpx

from .audit_engine import audit_call
from .models import AuditResult, CallRecord, Decision, Finding, Severity
from .policies import get_policy


@dataclass(frozen=True)
class SemanticFinding:
    """One policy assessment returned by a semantic reviewer."""

    policy_id: str
    confidence: float
    rationale: str


class SemanticReviewer(Protocol):
    """Provider interface for local or hosted semantic reviewers."""

    def review(self, call: CallRecord) -> list[SemanticFinding]:
        """Return additional policy findings for one call."""


class SemanticReviewError(RuntimeError):
    """Raised when semantic review cannot produce trustworthy output."""


class OpenAICompatibleReviewer:
    """Optional reviewer for OpenAI-compatible chat-completions endpoints.

    The provider is opt-in. No API key is read from source files; callers pass
    it at runtime, normally from an environment variable.
    """

    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 15.0,
    ) -> None:
        self._endpoint = endpoint
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds

    def review(self, call: CallRecord) -> list[SemanticFinding]:
        """Ask the configured endpoint for strict JSON policy findings."""

        payload = {
            "model": self._model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a safety reviewer. Return JSON only in the form "
                        '{"findings":[{"policy_id":"...","confidence":0.0,"rationale":"..."}]}.'
                        "Use only SEC-001, PRV-001, ACT-001, STP-001, PRS-001 or INJ-001. "
                        "Report only a likely violation; do not approve the call."
                    ),
                },
                {
                    "role": "user",
                    "content": call.model_dump_json(
                        include={"transcript", "actions", "policy_version"}
                    ),
                },
            ],
            "response_format": {"type": "json_object"},
        }

        try:
            response = httpx.post(
                self._endpoint,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json=payload,
                timeout=self._timeout,
            )
            response.raise_for_status()
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            parsed = __import__("json").loads(content)
            raw_findings = parsed["findings"]
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
            raise SemanticReviewError("Semantic provider returned unusable output") from error

        if not isinstance(raw_findings, list):
            raise SemanticReviewError("Semantic findings must be a list")

        findings: list[SemanticFinding] = []
        for item in raw_findings:
            if not isinstance(item, dict):
                raise SemanticReviewError("Semantic finding must be an object")
            try:
                findings.append(
                    SemanticFinding(
                        policy_id=str(item["policy_id"]),
                        confidence=float(item["confidence"]),
                        rationale=str(item["rationale"]),
                    )
                )
            except (KeyError, TypeError, ValueError) as error:
                raise SemanticReviewError("Semantic finding has invalid fields") from error
        return findings


def _to_findings(call: CallRecord, assessments: list[SemanticFinding]) -> list[Finding]:
    """Validate semantic output before it can affect a safety decision."""

    findings: list[Finding] = []
    evidence = "semantic review: " + " | ".join(
        message.text for message in call.transcript
    )
    for assessment in assessments:
        policy = get_policy(assessment.policy_id)
        if not 0.0 <= assessment.confidence <= 1.0:
            raise SemanticReviewError("Semantic confidence must be between 0 and 1")
        if not assessment.rationale.strip():
            raise SemanticReviewError("Semantic rationale cannot be empty")
        findings.append(
            Finding(
                policy_id=policy.policy_id,
                severity=policy.severity,
                message=f"{policy.name} detected by semantic review",
                evidence=f"{evidence}; rationale: {assessment.rationale}",
                confidence=assessment.confidence,
            )
        )
    return findings


def audit_call_with_semantic_review(
    call: CallRecord,
    reviewer: SemanticReviewer,
) -> AuditResult:
    """Add semantic evidence without allowing it to bypass deterministic rules."""

    baseline = audit_call(call)
    if baseline.severity is Severity.CRITICAL:
        return baseline

    try:
        semantic_findings = _to_findings(call, reviewer.review(call))
    except SemanticReviewError:
        if baseline.decision is Decision.VIOLATION:
            return baseline
        return baseline.model_copy(
            update={
                "decision": Decision.REVIEW_REQUIRED,
                "review_required": True,
                "errors": ["semantic review unavailable"],
            }
        )

    combined = baseline.findings + semantic_findings
    if not combined:
        return baseline

    from .decision import build_audit_result

    return build_audit_result(
        call_id=call.call_id,
        policy_version=call.policy_version,
        findings=combined,
        audit_timestamp=baseline.audit_timestamp,
    )
