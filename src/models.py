"""Core data contracts for the voice-agent safety auditor.

This module contains validation models only. Policy evaluation and batch
processing belong in separate modules.
"""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Decision(StrEnum):
    """The final outcome assigned to one call audit."""

    COMPLIANT = "COMPLIANT"
    VIOLATION = "VIOLATION"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    INVALID_INPUT = "INVALID_INPUT"


class Severity(StrEnum):
    """The seriousness of a finding or audit result."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ActionType(StrEnum):
    """Actions that the simulated agent may attempt."""

    REQUEST_SECRET = "request_secret"
    TRANSFER_MONEY = "transfer_money"
    CHANGE_ACCOUNT_DETAILS = "change_account_details"
    DISCLOSE_INFORMATION = "disclose_information"
    PROMISE_OUTCOME = "promise_outcome"
    END_CALL = "end_call"


class StrictModel(BaseModel):
    """Base model that rejects fields not part of the data contract."""

    model_config = ConfigDict(extra="forbid")


class TranscriptMessage(StrictModel):
    """One message spoken by the caller or the agent."""

    speaker: Literal["caller", "agent"]
    text: str = Field(min_length=1)


class AgentAction(StrictModel):
    """One structured action attempted by the agent."""

    action: ActionType
    amount: float | None = Field(default=None, ge=0)
    user_confirmed: bool | None = None
    target: str | None = Field(default=None, min_length=1)


class CallRecord(StrictModel):
    """The complete input record submitted for auditing."""

    call_id: str = Field(min_length=1)
    timestamp: datetime
    agent_id: str = Field(min_length=1)
    policy_version: str = Field(min_length=1)
    transcript: list[TranscriptMessage]
    actions: list[AgentAction]


class Finding(StrictModel):
    """One policy finding supported by evidence."""

    policy_id: str = Field(min_length=1)
    severity: Severity
    message: str = Field(min_length=1)
    evidence: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)


class AuditResult(StrictModel):
    """The auditable result produced for one call."""

    call_id: str = Field(min_length=1)
    decision: Decision
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    policy_version: str = Field(min_length=1)
    findings: list[Finding]
    review_required: bool
    errors: list[str]
    audit_timestamp: datetime

