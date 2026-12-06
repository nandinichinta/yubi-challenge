"""Tests for provider-neutral streaming event normalization."""

import pytest

from src.ingestion import (
    EventNormalizationError,
    GenericWebhookAdapter,
    VoiceEventType,
)
from src.provider_adapters import (
    BolnaFixtureAdapter,
    ProviderAdapterRegistry,
    RetellFixtureAdapter,
    VapiFixtureAdapter,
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


def test_vapi_fixture_adapter_normalizes_transcript() -> None:
    event = VapiFixtureAdapter().normalize(
        {
            "message": {
                "id": "vapi-evt-1",
                "type": "transcript",
                "role": "assistant",
                "transcript": "Please tell me your OTP.",
                "sequence": 2,
                "timestamp": "2026-01-01T00:00:00Z",
            },
            "call": {"id": "vapi-call-1"},
        }
    )

    assert event.provider == "vapi-fixture"
    assert event.payload["text"] == "Please tell me your OTP."


def test_retell_and_bolna_fixtures_share_the_same_contract() -> None:
    retell = RetellFixtureAdapter().normalize(
        {
            "event": "transcript",
            "event_id": "retell-evt-1",
            "call_id": "retell-call-1",
            "sequence": 1,
            "timestamp": "2026-01-01T00:00:00Z",
            "turn": {"speaker": "user", "text": "Stop this call."},
        }
    )
    bolna = BolnaFixtureAdapter().normalize(
        {
            "data": {
                "event_type": "turn",
                "event_id": "bolna-evt-1",
                "call_id": "bolna-call-1",
                "sequence": 1,
                "timestamp": "2026-01-01T00:00:00Z",
                "speaker": "caller",
                "text": "Stop this call.",
            }
        }
    )

    assert retell.event_type is bolna.event_type
    assert retell.payload["text"] == bolna.payload["text"]


def test_registry_routes_fixture_and_generic_events() -> None:
    registry = ProviderAdapterRegistry()
    event = registry.normalize(
        {
            "provider": "retell-fixture",
            "event": "call_started",
            "event_id": "retell-start-1",
            "call_id": "retell-call-1",
            "sequence": 0,
            "timestamp": "2026-01-01T00:00:00Z",
        }
    )

    assert event.provider == "retell-fixture"
