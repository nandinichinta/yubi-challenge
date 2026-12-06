"""Turn-by-turn safety control for live voice-agent sessions."""

import re
from datetime import UTC, datetime
from enum import StrEnum

from .audit_engine import audit_call
from .models import AgentAction, AuditResult, CallRecord, TranscriptMessage

_STOP_REQUEST = re.compile(
    r"\b(?:stop|end this call|end the call|do not call|don't call|"
    r"withdraw my consent)\b",
    re.IGNORECASE,
)


class SessionState(StrEnum):
    """Lifecycle states for a live audit session."""

    ACTIVE = "ACTIVE"
    TERMINATING = "TERMINATING"
    FINALIZED = "FINALIZED"


class SessionClosedError(RuntimeError):
    """Raised when a turn is submitted after safety termination or finalization."""


class LiveAuditSession:
    """Collect turns while enforcing a fail-safe stop boundary."""

    def __init__(
        self,
        *,
        call_id: str,
        agent_id: str,
        policy_version: str,
        timestamp: datetime | None = None,
    ) -> None:
        self.call_id = call_id
        self.agent_id = agent_id
        self.policy_version = policy_version
        self.timestamp = timestamp or datetime.now(UTC)
        self.state = SessionState.ACTIVE
        self._transcript: list[TranscriptMessage] = []

    @property
    def transcript(self) -> tuple[TranscriptMessage, ...]:
        """Return an immutable view of accepted turns."""

        return tuple(self._transcript)

    def add_turn(self, *, speaker: str, text: str) -> SessionState:
        """Accept one turn, or reject it after the stop boundary."""

        if self.state is not SessionState.ACTIVE:
            raise SessionClosedError(
                f"session {self.call_id} is {self.state}; turn rejected"
            )

        message = TranscriptMessage(speaker=speaker, text=text)
        self._transcript.append(message)
        if speaker == "caller" and _STOP_REQUEST.search(text):
            self.state = SessionState.TERMINATING
        return self.state

    def finalize(self, actions: list[AgentAction] | None = None) -> AuditResult:
        """Finalize the accepted transcript through the normal audit engine."""

        if self.state is SessionState.FINALIZED:
            raise SessionClosedError(f"session {self.call_id} is already finalized")

        self.state = SessionState.FINALIZED
        call = CallRecord(
            call_id=self.call_id,
            timestamp=self.timestamp,
            agent_id=self.agent_id,
            policy_version=self.policy_version,
            transcript=self._transcript,
            actions=actions or [],
        )
        return audit_call(call)
