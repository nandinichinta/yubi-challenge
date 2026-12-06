"""Tamper-evident chaining for audit results.

The chain is an integrity aid, not a digital signature. A verifier can detect
record modification, removal or reordering when it has the original chain.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .models import AuditResult

CHAIN_ALGORITHM = "sha256"
GENESIS_HASH = "0" * 64


class EvidenceChainError(ValueError):
    """Raised when an evidence chain is malformed or has been tampered with."""


def _canonical_json(value: dict[str, Any]) -> bytes:
    """Serialize a record deterministically before hashing it."""

    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def _record_hash(record: dict[str, Any]) -> str:
    """Hash a chain record excluding its stored hash field."""

    hash_input = {key: value for key, value in record.items() if key != "record_hash"}
    return hashlib.sha256(_canonical_json(hash_input)).hexdigest()


def build_chain(results: list[AuditResult]) -> list[dict[str, Any]]:
    """Build a deterministic hash chain from ordered audit results."""

    chain: list[dict[str, Any]] = []
    previous_hash = GENESIS_HASH

    for sequence, result in enumerate(results, start=1):
        record: dict[str, Any] = {
            "sequence": sequence,
            "previous_hash": previous_hash,
            "audit_result": result.model_dump(mode="json"),
            "hash_algorithm": CHAIN_ALGORITHM,
        }
        record["record_hash"] = _record_hash(record)
        chain.append(record)
        previous_hash = record["record_hash"]

    return chain


def write_evidence_chain(path: str | Path, results: list[AuditResult]) -> None:
    """Write one tamper-evident chain record per audit result."""

    chain = build_chain(results)
    with Path(path).open("w", encoding="utf-8") as output_file:
        output_file.writelines(
            json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n"
            for record in chain
        )


def verify_chain(path: str | Path) -> int:
    """Verify a chain file and return the number of verified records."""

    previous_hash = GENESIS_HASH
    expected_sequence = 1

    with Path(path).open(encoding="utf-8") as input_file:
        for raw_line in input_file:
            if not raw_line.strip():
                continue
            try:
                record = json.loads(raw_line)
            except json.JSONDecodeError as error:
                raise EvidenceChainError("chain contains invalid JSON") from error

            if not isinstance(record, dict):
                raise EvidenceChainError("chain record must be an object")
            if record.get("sequence") != expected_sequence:
                raise EvidenceChainError("chain sequence is missing or reordered")
            if record.get("previous_hash") != previous_hash:
                raise EvidenceChainError("chain link does not match previous record")
            if record.get("hash_algorithm") != CHAIN_ALGORITHM:
                raise EvidenceChainError("unsupported chain hash algorithm")
            if record.get("record_hash") != _record_hash(record):
                raise EvidenceChainError("chain record hash does not match content")
            if not isinstance(record.get("audit_result"), dict):
                raise EvidenceChainError("chain audit result must be an object")

            previous_hash = record["record_hash"]
            expected_sequence += 1

    return expected_sequence - 1
