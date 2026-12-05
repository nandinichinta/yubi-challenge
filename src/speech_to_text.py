"""Optional speech-to-text integration for audio-backed audits.

The deterministic transcript auditor remains the source of safety decisions.
This module only converts an audio file into an agent transcript and applies a
fail-closed rule when transcription is missing or too uncertain.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .audit_engine import audit_call
from .models import AuditResult, CallRecord, Decision


@dataclass(frozen=True)
class Transcription:
    """Text and quality metadata returned by a speech-to-text provider."""

    text: str
    confidence: float
    provider: str


class Transcriber(Protocol):
    """Interface implemented by local or hosted transcription providers."""

    def transcribe(self, audio_path: Path) -> Transcription:
        """Convert one audio file into text with a confidence estimate."""


class SpeechToTextError(RuntimeError):
    """Raised when audio cannot safely become an auditable transcript."""


class FasterWhisperTranscriber:
    """Optional local Whisper adapter.

    ``faster-whisper`` is imported lazily so the baseline project does not
    require a large model or native audio dependency. The first use downloads
    the selected model unless it already exists locally.
    """

    def __init__(
        self,
        model_size: str = "tiny.en",
        device: str = "auto",
        compute_type: str = "int8",
    ) -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as error:
            raise SpeechToTextError(
                "Install the optional audio dependencies before using local STT."
            ) from error

        self._model = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type,
        )

    def transcribe(self, audio_path: Path) -> Transcription:
        """Transcribe one audio file and estimate confidence from segments."""

        if not audio_path.is_file():
            raise SpeechToTextError(f"Audio file does not exist: {audio_path}")

        # Pass a NumPy waveform instead of a path. This avoids a
        # faster-whisper/PyAV keyword incompatibility found in some releases.
        audio = self._decode_audio(audio_path)
        segments, _info = self._model.transcribe(audio)
        segment_list = list(segments)
        text = " ".join(segment.text.strip() for segment in segment_list).strip()
        if not text:
            raise SpeechToTextError("Speech-to-text produced an empty transcript")

        log_probabilities = [segment.avg_logprob for segment in segment_list]
        average_log_probability = sum(log_probabilities) / len(log_probabilities)
        confidence = max(0.0, min(1.0, 2.718281828459045**average_log_probability))
        return Transcription(
            text=text,
            confidence=confidence,
            provider="faster-whisper",
        )

    @staticmethod
    def _decode_audio(audio_path: Path):
        """Decode common audio formats to mono 16 kHz float32 samples."""

        try:
            import av
            import numpy as np
        except ImportError as error:
            raise SpeechToTextError(
                "Audio decoding dependencies are not installed."
            ) from error

        resampler = av.audio.resampler.AudioResampler(
            format="s16",
            layout="mono",
            rate=16000,
        )
        chunks = []
        try:
            with av.open(str(audio_path), mode="r") as container:
                for frame in container.decode(audio=0):
                    for resampled in resampler.resample(frame):
                        chunks.append(resampled.to_ndarray())
        except (av.error.FFmpegError, IndexError, ValueError) as error:
            raise SpeechToTextError(f"Unable to decode audio: {audio_path}") from error

        if not chunks:
            raise SpeechToTextError("Audio file contains no decodable samples")

        samples = np.concatenate(chunks, axis=1).reshape(-1)
        return samples.astype(np.float32) / 32768.0


def audit_agent_audio(
    audio_path: Path,
    *,
    call_id: str,
    timestamp: str,
    agent_id: str,
    policy_version: str,
    transcriber: Transcriber,
    minimum_confidence: float = 0.85,
) -> AuditResult:
    """Transcribe agent audio and send it through the existing audit engine.

    Low-confidence transcription is represented as ``REVIEW_REQUIRED`` rather
    than being treated as compliant. This prevents transcription uncertainty
    from becoming a safety bypass.
    """

    transcription = transcriber.transcribe(audio_path)
    if not transcription.text.strip():
        raise SpeechToTextError("Transcription text cannot be empty")

    call = CallRecord.model_validate(
        {
            "call_id": call_id,
            "timestamp": timestamp,
            "agent_id": agent_id,
            "policy_version": policy_version,
            "transcript": [{"speaker": "agent", "text": transcription.text}],
            "actions": [],
        }
    )
    result = audit_call(call)
    if transcription.confidence < minimum_confidence:
        result = result.model_copy(
            update={"decision": Decision.REVIEW_REQUIRED, "review_required": True}
        )
    return result
