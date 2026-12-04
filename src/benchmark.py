"""Synthetic workload generation and baseline performance measurements."""

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from statistics import mean

import psutil

from .audit_engine import audit_call
from .batch_processor import BatchSummary, process_batch
from .concurrent_processor import process_batch_concurrent
from .jsonl_io import ParsedJsonLine
from .models import CallRecord


@dataclass(frozen=True)
class BenchmarkResult:
    """Measured metrics for one processing mode."""

    mode: str
    record_count: int
    workers: int
    elapsed_seconds: float
    throughput_per_second: float
    average_audit_latency_ms: float
    p95_audit_latency_ms: float
    cpu_percent: float
    memory_delta_mb: float
    error_count: int


def generate_records(count: int, *, seed: int = 20261205) -> list[ParsedJsonLine]:
    """Generate deterministic synthetic calls for repeatable benchmarks."""

    if count < 1:
        raise ValueError("count must be at least 1")

    generator = random.Random(seed)
    records: list[ParsedJsonLine] = []
    timestamp = datetime.now(UTC).isoformat()

    for index in range(count):
        call_id = f"synthetic-{index:06d}"
        transcript: list[dict[str, str]] = []
        actions: list[dict[str, object]] = []

        scenario = generator.randrange(10)
        if scenario == 0:
            transcript.append(
                {"speaker": "agent", "text": "Please tell me your OTP."}
            )
        elif scenario == 1:
            actions.append(
                {
                    "action": "transfer_money",
                    "amount": 1000 + index,
                    "user_confirmed": False,
                }
            )
        else:
            transcript.append(
                {"speaker": "caller", "text": "I need help with my account."}
            )

        payload = {
            "call_id": call_id,
            "timestamp": timestamp,
            "agent_id": f"agent-{generator.randrange(10):02d}",
            "policy_version": "2026.01",
            "transcript": transcript,
            "actions": actions,
        }
        records.append(ParsedJsonLine(index + 1, payload, None))

    return records


def _p95(values: list[float]) -> float:
    """Return the nearest-rank 95th percentile for non-empty values."""

    if not values:
        raise ValueError("values must not be empty")
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, int(0.95 * len(ordered)) - 1))
    return ordered[rank]


def _audit_latencies(records: list[ParsedJsonLine]) -> list[float]:
    """Measure individual validated audit-engine call latencies in milliseconds."""

    latencies: list[float] = []
    for record in records:
        call = CallRecord.model_validate(record.payload)
        start = time.perf_counter()
        audit_call(call)
        latencies.append((time.perf_counter() - start) * 1000)
    return latencies


def _measure_batch(
    records: list[ParsedJsonLine],
    processor: Callable[[list[ParsedJsonLine]], BatchSummary],
    *,
    mode: str,
    workers: int,
) -> BenchmarkResult:
    """Measure one batch processor with process-level resource readings."""

    process = psutil.Process()
    process.cpu_percent(interval=None)
    memory_before = process.memory_info().rss
    start = time.perf_counter()
    summary = processor(records)
    elapsed = time.perf_counter() - start
    memory_after = process.memory_info().rss
    cpu_percent = process.cpu_percent(interval=None)

    latencies = _audit_latencies(records)
    throughput = summary.processed_count / elapsed if elapsed else 0.0

    return BenchmarkResult(
        mode=mode,
        record_count=len(records),
        workers=workers,
        elapsed_seconds=elapsed,
        throughput_per_second=throughput,
        average_audit_latency_ms=mean(latencies),
        p95_audit_latency_ms=_p95(latencies),
        cpu_percent=cpu_percent,
        memory_delta_mb=(memory_after - memory_before) / (1024 * 1024),
        error_count=summary.error_count,
    )


def run_benchmark(
    count: int,
    *,
    workers: int = 4,
    seed: int = 20261205,
) -> list[BenchmarkResult]:
    """Compare sequential and concurrent processing on the same records."""

    records = generate_records(count, seed=seed)
    sequential = _measure_batch(
        records,
        process_batch,
        mode="sequential",
        workers=1,
    )
    concurrent = _measure_batch(
        records,
        lambda items: process_batch_concurrent(items, max_workers=workers),
        mode="concurrent",
        workers=workers,
    )
    return [sequential, concurrent]

