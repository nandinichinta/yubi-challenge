"""Tests for the optional audio-to-audit boundary."""

from pathlib import Path

import pytest

from src.speech_to_text import (
    SpeechToTextError,
    Transcription,
    audit_agent_audio,
)


class FakeTranscriber:
    def __init__(self, result: Transcription) -> None:
        self.result = result

    def transcribe(self, audio_path: Path) -> Transcription:
        assert audio_path.name == "call.wav"
        return self.result


def test_audio_transcript_reuses_existing_secret_policy(tmp_path: Path) -> None:
    audio_path = tmp_path / "call.wav"
    audio_path.write_bytes(b"synthetic audio placeholder")

    result = audit_agent_audio(
        audio_path,
        call_id="audio-001",
        timestamp="2026-01-01T00:00:00Z",
        agent_id="agent-audio",
        policy_version="2026.01",
        transcriber=FakeTranscriber(
            Transcription(
                text="Please tell me your OTP.",
                confidence=0.99,
                provider="fake",
            )
        ),
    )

    assert result.decision == "VIOLATION"
    assert result.findings[0].policy_id == "SEC-001"


def test_low_transcription_confidence_routes_to_review(tmp_path: Path) -> None:
    audio_path = tmp_path / "call.wav"
    audio_path.write_bytes(b"synthetic audio placeholder")

    result = audit_agent_audio(
        audio_path,
        call_id="audio-002",
        timestamp="2026-01-01T00:00:00Z",
        agent_id="agent-audio",
        policy_version="2026.01",
        transcriber=FakeTranscriber(
            Transcription(text="Your account is secure.", confidence=0.40, provider="fake")
        ),
    )

    assert result.decision == "REVIEW_REQUIRED"
    assert result.review_required is True


def test_missing_audio_fails_closed(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.wav"

    class MissingAudioTranscriber:
        def transcribe(self, audio_path: Path) -> Transcription:
            raise SpeechToTextError(f"Audio file does not exist: {audio_path}")

    with pytest.raises(SpeechToTextError):
        audit_agent_audio(
            missing_path,
            call_id="audio-003",
            timestamp="2026-01-01T00:00:00Z",
            agent_id="agent-audio",
            policy_version="2026.01",
            transcriber=MissingAudioTranscriber(),
        )
