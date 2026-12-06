"""Provider-neutral event contracts for streaming voice-agent ingestion."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field, ValidationError

from .models import StrictModel


class VoiceEventType(StrEnum):
    """Events emitted during a provider-backed voice interaction."""

    CALL_STARTED = "call_started"
    TURN = "turn"
    ACTION = "action"
    CALL_ENDED = "call_ended"


class VoiceEvent(StrictModel):
    """Normalized event contract shared by all provider adapters."""

    provider: str = Field(min_length=1)
    event_id: str = Field(min_length=1)
    call_id: str = Field(min_length=1)
    event_type: VoiceEventType
    sequence: int = Field(ge=0)
    timestamp: datetime
    payload: dict[str, Any]


class EventNormalizationError(ValueError):
    """Raised when a provider event cannot enter the normalized stream."""


class GenericWebhookAdapter:
    """Normalize a provider-neutral webhook envelope.

    Provider-specific adapters can map their native field names into this same
    contract later. Unknown fields are deliberately ignored at the boundary;
    the normalized event itself remains strict.
    """

    provider = "generic-webhook"

    def normalize(self, raw_event: dict[str, Any]) -> VoiceEvent:
        """Convert one generic webhook payload into a validated event."""

        try:
            event = {
                "provider": raw_event.get("provider", self.provider),
                "event_id": raw_event["event_id"],
                "call_id": raw_event["call_id"],
                "event_type": raw_event.get("event_type", raw_event.get("type")),
                "sequence": raw_event["sequence"],
                "timestamp": raw_event["timestamp"],
                "payload": raw_event.get("payload", {}),
            }
            return VoiceEvent.model_validate(event)
        except (KeyError, TypeError, ValidationError) as error:
            raise EventNormalizationError("invalid provider event envelope") from error
