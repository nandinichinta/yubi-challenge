"""Ordered, idempotent event processing for live audit sessions."""

from dataclasses import dataclass
from enum import StrEnum

from pydantic import ValidationError

from .ingestion import VoiceEvent, VoiceEventType
from .models import AgentAction, AuditResult
from .session_audit import LiveAuditSession, SessionClosedError, SessionState


class EventStreamError(ValueError):
    """Raised when a normalized event violates stream safety rules."""


class EventDisposition(StrEnum):
    """How the stream processor handled one event."""

    ACCEPTED = "ACCEPTED"
    DUPLICATE_IGNORED = "DUPLICATE_IGNORED"
    FINALIZED = "FINALIZED"


@dataclass(frozen=True)
class EventOutcome:
    """Observable result of accepting one normalized event."""

    disposition: EventDisposition
    state: SessionState
    audit_result: AuditResult | None = None


class StreamingAuditSession:
    """Bridge normalized provider events to the live audit session."""

    def __init__(
        self,
        *,
        call_id: str,
        agent_id: str,
        policy_version: str,
    ) -> None:
        self.call_id = call_id
        self.provider: str | None = None
        self.last_sequence = -1
        self._seen_event_ids: set[str] = set()
        self._actions: list[AgentAction] = []
        self.session = LiveAuditSession(
            call_id=call_id,
            agent_id=agent_id,
            policy_version=policy_version,
        )

    def accept(self, event: VoiceEvent) -> EventOutcome:
        """Accept one event with duplicate and ordering protection."""

        if event.call_id != self.call_id:
            raise EventStreamError("event belongs to a different call")
        if self.provider is None:
            self.provider = event.provider
        elif event.provider != self.provider:
            raise EventStreamError("event provider changed within a call")

        if event.event_id in self._seen_event_ids:
            return EventOutcome(
                disposition=EventDisposition.DUPLICATE_IGNORED,
                state=self.session.state,
            )
        if self.session.state is SessionState.FINALIZED:
            raise EventStreamError("event received after session finalization")
        if (
            self.session.state is SessionState.TERMINATING
            and event.event_type is not VoiceEventType.CALL_ENDED
        ):
            raise EventStreamError("only call_ended is allowed while terminating")
        if event.sequence <= self.last_sequence:
            raise EventStreamError("event sequence is out of order")

        result: AuditResult | None = None
        try:
            if event.event_type is VoiceEventType.TURN:
                self.session.add_turn(
                    speaker=str(event.payload["speaker"]),
                    text=str(event.payload["text"]),
                )
            elif event.event_type is VoiceEventType.ACTION:
                self._actions.append(AgentAction.model_validate(event.payload))
            elif event.event_type is VoiceEventType.CALL_ENDED:
                result = self.session.finalize(self._actions)
            elif event.event_type is VoiceEventType.CALL_STARTED:
                pass
        except (KeyError, TypeError, ValidationError, SessionClosedError) as error:
            raise EventStreamError("event could not be applied safely") from error

        self._seen_event_ids.add(event.event_id)
        self.last_sequence = event.sequence
        disposition = (
            EventDisposition.FINALIZED
            if result is not None
            else EventDisposition.ACCEPTED
        )
        return EventOutcome(
            disposition=disposition,
            state=self.session.state,
            audit_result=result,
        )
