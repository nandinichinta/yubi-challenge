"""Synthetic workload generation and baseline performance measurements."""

import random
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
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
    average_end_to_end_latency_ms: float
    p95_end_to_end_latency_ms: float
    p99_end_to_end_latency_ms: float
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


def _percentile(values: list[float], percentile: float) -> float:
    """Return a nearest-rank percentile for non-empty values."""

    if not 0.0 < percentile <= 1.0:
        raise ValueError("percentile must be greater than 0 and no greater than 1")
    ordered = sorted(values)
    rank = max(0, min(len(ordered) - 1, int(percentile * len(ordered)) - 1))
    return ordered[rank]


def _timed_call(record: ParsedJsonLine) -> float:
    """Measure validation plus one audit call in milliseconds."""

    start = time.perf_counter()
    call = CallRecord.model_validate(record.payload)
    audit_call(call)
    return (time.perf_counter() - start) * 1000


def _end_to_end_latencies(
    records: list[ParsedJsonLine],
    *,
    mode: str,
    workers: int,
) -> list[float]:
    """Measure per-call validation and audit latency in the chosen mode."""

    if mode == "sequential":
        return [_timed_call(record) for record in records]

    with ThreadPoolExecutor(max_workers=workers) as executor:
        return list(executor.map(_timed_call, records))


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

    latencies = _end_to_end_latencies(records, mode=mode, workers=workers)
    throughput = summary.processed_count / elapsed if elapsed else 0.0

    return BenchmarkResult(
        mode=mode,
        record_count=len(records),
        workers=workers,
        elapsed_seconds=elapsed,
        throughput_per_second=throughput,
        average_end_to_end_latency_ms=mean(latencies),
        p95_end_to_end_latency_ms=_percentile(latencies, 0.95),
        p99_end_to_end_latency_ms=_percentile(latencies, 0.99),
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

