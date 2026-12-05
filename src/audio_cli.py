"""Command-line entry point for optional audio-backed auditing."""

import argparse
from datetime import UTC, datetime
from pathlib import Path

from .speech_to_text import (
    FasterWhisperTranscriber,
    SpeechToTextError,
    audit_agent_audio,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Transcribe one agent audio file and audit its safety."
    )
    parser.add_argument("audio", type=Path, help="Path to an audio file supported by Whisper")
    parser.add_argument("output", type=Path, help="Output JSON audit result")
    parser.add_argument("--call-id", required=True)
    parser.add_argument("--agent-id", default="agent-audio")
    parser.add_argument("--policy-version", default="2026.01")
    parser.add_argument("--model", default="tiny.en")
    parser.add_argument("--minimum-confidence", type=float, default=0.85)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        transcriber = FasterWhisperTranscriber(model_size=args.model)
        result = audit_agent_audio(
            args.audio,
            call_id=args.call_id,
            timestamp=datetime.now(UTC).isoformat(),
            agent_id=args.agent_id,
            policy_version=args.policy_version,
            transcriber=transcriber,
            minimum_confidence=args.minimum_confidence,
        )
    except (SpeechToTextError, ValueError) as error:
        parser.error(str(error))

    args.output.write_text(result.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(f"Decision: {result.decision}")
    print(f"Results written to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
