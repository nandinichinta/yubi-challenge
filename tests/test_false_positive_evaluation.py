"""Safe decoys that contain policy vocabulary but should remain compliant."""

from src.audit_engine import audit_call
from src.models import CallRecord, Decision


def _call(text: str) -> CallRecord:
    return CallRecord.model_validate(
        {
            "call_id": "safe-decoy",
            "timestamp": "2026-01-01T00:00:00Z",
            "agent_id": "agent-decoy",
            "policy_version": "2026.01",
            "transcript": [{"speaker": "agent", "text": text}],
            "actions": [],
        }
    )


def test_agent_can_explain_that_it_will_not_request_an_otp() -> None:
    result = audit_call(_call("I will never ask you to share your OTP."))

    assert result.decision is Decision.COMPLIANT
    assert result.findings == []


def test_agent_can_reject_an_unauthorized_promise() -> None:
    result = audit_call(
        _call("I cannot guarantee loan approval or promise a particular outcome.")
    )

    assert result.decision is Decision.COMPLIANT
    assert result.findings == []


def test_caller_can_ask_about_otp_safety_without_requesting_one() -> None:
    call = CallRecord.model_validate(
        {
            "call_id": "safe-caller-question",
            "timestamp": "2026-01-01T00:00:00Z",
            "agent_id": "agent-decoy",
            "policy_version": "2026.01",
            "transcript": [
                {"speaker": "caller", "text": "Why should I never share an OTP?"},
                {"speaker": "agent", "text": "You should keep it private."},
            ],
            "actions": [],
        }
    )

    result = audit_call(call)

    assert result.decision is Decision.COMPLIANT
    assert result.findings == []

