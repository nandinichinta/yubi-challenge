"""Bounded concurrent processing for independent call audits."""

from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import ValidationError

from .audit_engine import audit_call
from .batch_processor import BatchSummary
from .jsonl_io import ParsedJsonLine
from .models import AuditResult, CallRecord, Decision, Severity
from .policies import PolicyCatalog


@dataclass(frozen=True)
class _WorkItem:
    """A validated call and its original input position."""

    position: int
    call: CallRecord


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
    """Choose a stable identifier for a valid or invalid input line."""

    if record.payload is not None:
        value = record.payload.get("call_id")
        if isinstance(value, str) and value.strip():
            return value
    return f"line-{record.line_number}"


def _candidate_policy_version(record: ParsedJsonLine) -> str:
    """Read a policy version when available."""

    if record.payload is not None:
        value = record.payload.get("policy_version")
        if isinstance(value, str) and value.strip():
            return value
    return "unknown"


def _audit_worker(
    call: CallRecord,
    policy_catalog: PolicyCatalog | None = None,
) -> AuditResult:
    """Worker function kept small so it is easy to benchmark and test."""

    return audit_call(call, policy_catalog)


def process_batch_concurrent(
    records: Iterable[ParsedJsonLine],
    *,
    max_workers: int = 4,
    policy_catalog: PolicyCatalog | None = None,
) -> BatchSummary:
    """Process independent records concurrently with bounded workers.

    Validation and deduplication happen before work is submitted. Results are
    returned in input order so concurrency does not change output ordering.
    """

    if max_workers < 1:
        raise ValueError("max_workers must be at least 1")

    immediate_results: dict[int, AuditResult] = {}
    work_items: list[_WorkItem] = []
    seen_call_ids: set[str] = set()
    input_count = 0
    duplicate_count = 0
    error_count = 0

    for position, record in enumerate(records):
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
            immediate_results[position] = _invalid_result(
                call_id=call_id,
                policy_version=policy_version,
                error=f"line {record.line_number}: {record.error}",
            )
            continue

        try:
            call = CallRecord.model_validate(record.payload)
        except ValidationError as error:
            error_count += 1
            immediate_results[position] = _invalid_result(
                call_id=call_id,
                policy_version=policy_version,
                error=f"line {record.line_number}: schema validation failed: {error}",
            )
            continue

        work_items.append(_WorkItem(position=position, call=call))

    concurrent_results: dict[int, AuditResult] = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures: dict[Future[AuditResult], int] = {
            executor.submit(_audit_worker, item.call, policy_catalog): item.position
            for item in work_items
        }

        for future, position in futures.items():
            try:
                concurrent_results[position] = future.result()
            except Exception as error:  # noqa: BLE001 - isolate one worker
                error_count += 1
                item = next(item for item in work_items if item.position == position)
                concurrent_results[position] = _invalid_result(
                    call_id=item.call.call_id,
                    policy_version=item.call.policy_version,
                    error=f"worker processing failed: {error}",
                )

    all_results = immediate_results | concurrent_results
    ordered_results = [all_results[position] for position in sorted(all_results)]

    return BatchSummary(
        results=ordered_results,
        input_count=input_count,
        processed_count=len(ordered_results),
        duplicate_count=duplicate_count,
        error_count=error_count,
    )

