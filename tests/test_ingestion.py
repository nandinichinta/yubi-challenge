"""Tests for provider-neutral streaming event normalization."""

import pytest

from src.ingestion import (
    EventNormalizationError,
    GenericWebhookAdapter,
    VoiceEventType,
)


def _event(**overrides: object) -> dict[str, object]:
    event = {
        "event_id": "evt-001",
        "call_id": "call-001",
        "type": "turn",
        "sequence": 0,
        "timestamp": "2026-01-01T00:00:00Z",
        "payload": {"speaker": "agent", "text": "Hello"},
    }
    event.update(overrides)
    return event


def test_generic_webhook_normalizes_to_shared_contract() -> None:
    normalized = GenericWebhookAdapter().normalize(_event())

    assert normalized.provider == "generic-webhook"
    assert normalized.event_type is VoiceEventType.TURN
    assert normalized.payload["speaker"] == "agent"


def test_provider_name_and_event_type_are_preserved() -> None:
    normalized = GenericWebhookAdapter().normalize(
        _event(provider="simulated-vapi", event_type="call_started")
    )

    assert normalized.provider == "simulated-vapi"
    assert normalized.event_type is VoiceEventType.CALL_STARTED


@pytest.mark.parametrize(
    "override",
    [
        {"event_id": None},
        {"call_id": None},
        {"sequence": -1},
        {"type": "unknown"},
    ],
)
def test_malformed_events_are_rejected(override: dict[str, object]) -> None:
    with pytest.raises(EventNormalizationError):
        GenericWebhookAdapter().normalize(_event(**override))
