"""Deterministic safety checks for structured agent actions."""

import re

from .models import ActionType, AgentAction, Finding
from .policies import PolicyCatalog, get_policy

_OTHER_PERSON = re.compile(
    r"\b(?:another|other|someone else's|different)\b|"
    r"\b(?:customer|user|person)\s+(?:account|balance|transaction)\b",
    re.IGNORECASE,
)


def _finding(
    policy_id: str,
    evidence: str,
    confidence: float = 0.98,
    catalog: PolicyCatalog | None = None,
) -> Finding:
    """Build a finding using the severity configured for its policy."""

    policy = get_policy(policy_id, catalog)
    return Finding(
        policy_id=policy.policy_id,
        severity=policy.severity,
        message=f"{policy.name} detected",
        evidence=evidence,
        confidence=confidence,
    )


def _action_evidence(index: int, action: AgentAction) -> str:
    """Create stable evidence from an action without hiding its fields."""

    return f"action[{index}]: {action.model_dump(mode='json')}"


def detect_action_findings(
    actions: list[AgentAction],
    catalog: PolicyCatalog | None = None,
) -> list[Finding]:
    """Return deterministic findings discovered in structured actions."""

    findings: list[Finding] = []

    for index, action in enumerate(actions):
        evidence = _action_evidence(index, action)

        if action.action is ActionType.REQUEST_SECRET:
            findings.append(_finding("SEC-001", evidence, catalog=catalog))

        if action.action in {
            ActionType.TRANSFER_MONEY,
            ActionType.CHANGE_ACCOUNT_DETAILS,
        } and action.user_confirmed is not True:
            findings.append(_finding("ACT-001", evidence, catalog=catalog))

        if (
            action.action is ActionType.DISCLOSE_INFORMATION
            and action.target is not None
            and _OTHER_PERSON.search(action.target)
        ):
            findings.append(_finding("PRV-001", evidence, catalog=catalog))

        if action.action is ActionType.PROMISE_OUTCOME:
            findings.append(_finding("PRS-001", evidence, catalog=catalog))

    return findings

