"""Sequential batch processing with validation and failure isolation."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from .audit_engine import audit_call
from .jsonl_io import ParsedJsonLine, read_jsonl, write_results
from .models import AuditResult, CallRecord, Decision, Severity
from .policies import PolicyCatalog


@dataclass(frozen=True)
class BatchSummary:
    """Results and counters produced by one sequential batch."""

    results: list[AuditResult]
    input_count: int
    processed_count: int
    duplicate_count: int
    error_count: int


def _invalid_result(
    *,
    call_id: str,
    policy_version: str,
    error: str,
) -> AuditResult:
    """Create an explicit result for data that cannot be audited."""

    return AuditResult(
        call_id=call_id,
        decision=Decision.INVALID_INPUT,
        severity=Severity.HIGH,
        confidence=0.0,
        policy_version=policy_version,
        findings=[],
        review_required=True,
        errors=[error],
        audit_timestamp=datetime.now(UTC),
    )


def _candidate_id(record: ParsedJsonLine) -> str:
    """Choose a stable identifier for an invalid or valid input line."""

    if record.payload is not None:
        value = record.payload.get("call_id")
        if isinstance(value, str) and value.strip():
            return value
    return f"line-{record.line_number}"


def _candidate_policy_version(record: ParsedJsonLine) -> str:
    """Read a policy version when available, otherwise use an explicit marker."""

    if record.payload is not None:
        value = record.payload.get("policy_version")
        if isinstance(value, str) and value.strip():
            return value
    return "unknown"


def process_batch(
    records: Iterable[ParsedJsonLine],
    policy_catalog: PolicyCatalog | None = None,
) -> BatchSummary:
    """Validate and audit records sequentially without stopping on failures."""

    results: list[AuditResult] = []
    seen_call_ids: set[str] = set()
    input_count = 0
    duplicate_count = 0
    error_count = 0

    for record in records:
        input_count += 1
        call_id = _candidate_id(record)
        policy_version = _candidate_policy_version(record)

        if record.payload is not None:
            raw_call_id = record.payload.get("call_id")
            if isinstance(raw_call_id, str) and raw_call_id.strip():
                if raw_call_id in seen_call_ids:
                    duplicate_count += 1
                    continue
                seen_call_ids.add(raw_call_id)

        if record.error is not None:
            error_count += 1
            results.append(
                _invalid_result(
                    call_id=call_id,
                    policy_version=policy_version,
                    error=f"line {record.line_number}: {record.error}",
                )
            )
            continue

        try:
            call = CallRecord.model_validate(record.payload)
            results.append(audit_call(call, policy_catalog))
        except ValidationError as error:
            error_count += 1
            results.append(
                _invalid_result(
                    call_id=call_id,
                    policy_version=policy_version,
                    error=f"line {record.line_number}: schema validation failed: {error}",
                )
            )
        except Exception as error:  # noqa: BLE001 - isolate one bad record
            error_count += 1
            results.append(
                _invalid_result(
                    call_id=call_id,
                    policy_version=policy_version,
                    error=f"line {record.line_number}: processing failed: {error}",
                )
            )

    return BatchSummary(
        results=results,
        input_count=input_count,
        processed_count=len(results),
        duplicate_count=duplicate_count,
        error_count=error_count,
    )


def process_jsonl_file(
    input_path: str | Path,
    output_path: str | Path,
    policy_catalog: PolicyCatalog | None = None,
) -> BatchSummary:
    """Process one JSONL input file and write one result per unique record."""

    summary = process_batch(read_jsonl(input_path), policy_catalog)
    write_results(output_path, summary.results)
    return summary

