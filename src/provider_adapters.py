"""Simulated provider adapters for the normalized streaming event contract.

These fixtures demonstrate the adapter boundary. They are not official vendor
SDK integrations; real deployments would replace the field mappings with the
provider's documented webhook schemas.
"""

from typing import Any, Protocol

from .ingestion import EventNormalizationError, GenericWebhookAdapter, VoiceEvent


class ProviderAdapter(Protocol):
    """Interface implemented by one provider event mapper."""

    provider: str

    def normalize(self, raw_event: dict[str, Any]) -> VoiceEvent:
        """Map a provider event into a normalized event."""


def _event(
    *,
    provider: str,
    event_id: Any,
    call_id: Any,
    event_type: Any,
    sequence: Any,
    timestamp: Any,
    payload: dict[str, Any],
) -> VoiceEvent:
    """Build a strict normalized event and standardize adapter errors."""

    try:
        return VoiceEvent.model_validate(
            {
                "provider": provider,
                "event_id": event_id,
                "call_id": call_id,
                "event_type": event_type,
                "sequence": sequence,
                "timestamp": timestamp,
                "payload": payload,
            }
        )
    except (KeyError, TypeError, ValueError) as error:
        raise EventNormalizationError(
            f"invalid {provider} fixture event"
        ) from error


class VapiFixtureAdapter:
    """Map a small Vapi-shaped fixture into the normalized contract."""

    provider = "vapi-fixture"

    def normalize(self, raw_event: dict[str, Any]) -> VoiceEvent:
        message = raw_event["message"]
        call = raw_event["call"]
        message_type = message["type"]
        event_type = {
            "transcript": "turn",
            "status-update": "call_started",
            "end-of-call-report": "call_ended",
        }[message_type]
        payload = {
            "speaker": message["role"],
            "text": message["transcript"],
        } if event_type == "turn" else {}
        return _event(
            provider=self.provider,
            event_id=message["id"],
            call_id=call["id"],
            event_type=event_type,
            sequence=message.get("sequence", raw_event.get("sequence", 0)),
            timestamp=message["timestamp"],
            payload=payload,
        )


class RetellFixtureAdapter:
    """Map a small Retell-shaped fixture into the normalized contract."""

    provider = "retell-fixture"

    def normalize(self, raw_event: dict[str, Any]) -> VoiceEvent:
        turn = raw_event.get("turn", {})
        event_type = {
            "transcript": "turn",
            "call_started": "call_started",
            "call_ended": "call_ended",
        }[raw_event["event"]]
        payload = {
            "speaker": turn["speaker"],
            "text": turn["text"],
        } if event_type == "turn" else {}
        return _event(
            provider=self.provider,
            event_id=raw_event["event_id"],
            call_id=raw_event["call_id"],
            event_type=event_type,
            sequence=raw_event["sequence"],
            timestamp=raw_event["timestamp"],
            payload=payload,
        )


class BolnaFixtureAdapter:
    """Map a small Bolna-shaped fixture into the normalized contract."""

    provider = "bolna-fixture"

    def normalize(self, raw_event: dict[str, Any]) -> VoiceEvent:
        data = raw_event["data"]
        event_type = data["event_type"]
        payload = {
            "speaker": data["speaker"],
            "text": data["text"],
        } if event_type == "turn" else {}
        return _event(
            provider=self.provider,
            event_id=data["event_id"],
            call_id=data["call_id"],
            event_type=event_type,
            sequence=data["sequence"],
            timestamp=data["timestamp"],
            payload=payload,
        )


class ProviderAdapterRegistry:
    """Route provider events to a registered adapter with generic fallback."""

    def __init__(self) -> None:
        self._generic = GenericWebhookAdapter()
        self._adapters: dict[str, ProviderAdapter] = {
            VapiFixtureAdapter.provider: VapiFixtureAdapter(),
            RetellFixtureAdapter.provider: RetellFixtureAdapter(),
            BolnaFixtureAdapter.provider: BolnaFixtureAdapter(),
        }

    def normalize(self, raw_event: dict[str, Any]) -> VoiceEvent:
        """Normalize one event using its provider marker."""

        provider = raw_event.get("provider", self._generic.provider)
        adapter = self._adapters.get(provider, self._generic)
        return adapter.normalize(raw_event)
