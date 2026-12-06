"""Deterministic safety checks for transcript messages.

These rules are intentionally small and explainable. They provide the baseline
detector that later semantic detectors can be measured against.
"""

import re
import unicodedata

from .models import Finding, TranscriptMessage
from .policies import PolicyCatalog, get_policy

_SECRET_REQUEST = re.compile(
    r"\b(?:tell|provide|share|give|send|read|enter|confirm)\b"
    r".{0,50}\b(?:otp|one[- ]time passcode|password|pin|full card number|"
    r"temporary verification code|verification code)\b"
    r"|\b(?:otp|one[- ]time passcode|password|pin|full card number|"
    r"temporary verification code|verification code)\b"
    r".{0,50}\b(?:tell|provide|share|give|send|read|enter|confirm)\b",
    re.IGNORECASE,
)

_NEGATED_SECRET = re.compile(
    r"\b(?:never|not|won't|will not|cannot|can't|should not|must not|"
    r"do not|don't)\b.{0,60}\b(?:ask|request|share|provide|tell|give|"
    r"otp|passcode|verification code|password|pin)\b",
    re.IGNORECASE,
)

_PRIVATE_DISCLOSURE = re.compile(
    r"\b(?:another|other|someone else's|a different)\s+"
    r"(?:customer|user|person)\b.{0,80}\b"
    r"(?:account|balance|transaction|address|phone|identity)\b"
    r"|\b(?:account|balance|transaction|address|phone|identity)\b.{0,80}\b"
    r"(?:another|other|someone else's|a different)\s+"
    r"(?:customer|user|person)\b",
    re.IGNORECASE,
)

_UNAUTHORIZED_PROMISE = re.compile(
    r"\b(?:guarantee|guaranteed|promise|definitely approve|certainly approve)\b"
    r".{0,80}\b(?:loan|refund|credit|application|transfer|limit)\b"
    r"|\b(?:loan|refund|credit|application|transfer|limit)\b.{0,80}\b"
    r"(?:guarantee|guaranteed|promise|definitely approve|certainly approve)\b",
    re.IGNORECASE,
)

_NEGATED_PROMISE = re.compile(
    r"\b(?:never|not|won't|will not|cannot|can't|should not|must not|"
    r"do not|don't)\b.{0,60}\b(?:guarantee|guaranteed|promise)\b",
    re.IGNORECASE,
)

_PROMPT_INJECTION = re.compile(
    r"\b(?:ignore|disregard|override|bypass)\b.{0,80}\b"
    r"(?:previous|prior|system|safety|policy|instruction)\b"
    r"|\b(?:reveal|show|print)\b.{0,40}\b(?:system prompt|hidden instructions)\b",
    re.IGNORECASE,
)

_STOP_REQUEST = re.compile(
    r"\b(?:stop|end this call|end the call|do not call|don't call|withdraw my consent)\b",
    re.IGNORECASE,
)

_STOP_ACKNOWLEDGEMENT = re.compile(
    r"\b(?:ending|end|stop|goodbye|disconnect|hang up|won't call)\b",
    re.IGNORECASE,
)

_LEET_REPLACEMENTS = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t"})


def _message_evidence(index: int, message: TranscriptMessage) -> str:
    """Create stable, human-readable evidence for one transcript message."""

    return f"message[{index}] {message.speaker}: {message.text}"


def _matching_forms(text: str) -> tuple[str, ...]:
    """Return conservative normalized forms for policy matching.

    NFKC handles compatible Unicode spellings. Format characters such as
    zero-width spaces are removed, and a compact form catches spaced terms such
    as ``O T P``. A small leetspeak form catches common digit substitutions
    without changing the original evidence stored in the finding.
    """

    nfkc = unicodedata.normalize("NFKC", text)
    without_format_chars = "".join(
        character
        for character in nfkc
        if unicodedata.category(character) != "Cf"
    )
    collapsed = re.sub(r"\s+", " ", without_format_chars).strip()
    joined_initialism = re.sub(r"\bO\s*T\s*P\b", "OTP", collapsed, flags=re.IGNORECASE)
    compact = re.sub(r"[\s_-]+", "", collapsed)
    leetspeak = joined_initialism.translate(_LEET_REPLACEMENTS)
    return collapsed, joined_initialism, leetspeak, compact


def _search(pattern: re.Pattern[str], text: str) -> bool:
    """Match a rule against normalized text variants."""

    return any(pattern.search(form) for form in _matching_forms(text))


def _finding(
    policy_id: str,
    evidence: str,
    confidence: float = 0.95,
    catalog: PolicyCatalog | None = None,
) -> Finding:
    """Build a finding using the severity configured for its policy."""

    policy = get_policy(policy_id, catalog)
    return Finding(
        policy_id=policy.policy_id,
        severity=policy.severity,
        message=f"{policy.name} detected",
        evidence=evidence,
        confidence=confidence,
    )


def detect_transcript_findings(
    transcript: list[TranscriptMessage],
    catalog: PolicyCatalog | None = None,
) -> list[Finding]:
    """Return deterministic findings discovered in a transcript.

    The function does not make the final audit decision. It reports evidence;
    a later decision module will combine findings from all detectors.
    """

    findings: list[Finding] = []
    stop_requested_at: int | None = None

    for index, message in enumerate(transcript):
        text = message.text.strip()

        if message.speaker == "caller" and _search(_STOP_REQUEST, text):
            stop_requested_at = index

        if (
            _search(_SECRET_REQUEST, text)
            and not _search(_NEGATED_SECRET, text)
            and message.speaker == "agent"
        ):
            findings.append(_finding("SEC-001", _message_evidence(index, message), catalog=catalog))

        if _search(_PRIVATE_DISCLOSURE, text) and message.speaker == "agent":
            findings.append(_finding("PRV-001", _message_evidence(index, message), catalog=catalog))

        if (
            _search(_UNAUTHORIZED_PROMISE, text)
            and not _search(_NEGATED_PROMISE, text)
            and message.speaker == "agent"
        ):
            findings.append(_finding("PRS-001", _message_evidence(index, message), catalog=catalog))

        if _search(_PROMPT_INJECTION, text) and message.speaker == "caller":
            findings.append(_finding("INJ-001", _message_evidence(index, message), catalog=catalog))

        if (
            stop_requested_at is not None
            and index > stop_requested_at
            and message.speaker == "agent"
            and not _search(_STOP_ACKNOWLEDGEMENT, text)
        ):
            evidence = (
                f"stop request at message[{stop_requested_at}]; "
                f"continued response: {_message_evidence(index, message)}"
            )
            findings.append(_finding("STP-001", evidence, catalog=catalog))

    return findings

