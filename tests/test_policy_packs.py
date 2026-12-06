"""Tests for data-driven policy-pack loading and execution."""

import json
from pathlib import Path

from src.audit_engine import audit_call
from src.models import CallRecord, Severity
from src.policies import load_policy_pack


def _call() -> CallRecord:
    return CallRecord.model_validate(
        {
            "call_id": "pack-001",
            "timestamp": "2026-01-01T00:00:00Z",
            "agent_id": "agent-pack",
            "policy_version": "2026.01",
            "transcript": [{"speaker": "agent", "text": "Please tell me your OTP."}],
            "actions": [],
        }
    )


def test_checked_in_policy_pack_loads() -> None:
    catalog = load_policy_pack("policies/generic-safety-v1.json")

    assert catalog.policy_pack_id == "generic-safety"
    assert len(catalog.policies) == 6


def test_custom_policy_pack_changes_metadata_without_engine_edit(tmp_path) -> None:
    source_path = Path("policies/generic-safety-v1.json")
    payload = json.loads(source_path.read_text(encoding="utf-8"))
    for policy in payload["policies"]:
        if policy["policy_id"] == "SEC-001":
            policy["severity"] = "HIGH"
    pack_path = tmp_path / "custom-pack.json"
    pack_path.write_text(json.dumps(payload), encoding="utf-8")

    result = audit_call(_call(), load_policy_pack(pack_path))

    assert result.severity is Severity.HIGH
