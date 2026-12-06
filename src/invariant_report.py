"""Generate a machine-readable summary of safety invariant checks."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .audit_engine import audit_call
from .batch_processor import process_batch
from .benchmark import generate_records
from .concurrent_processor import process_batch_concurrent
from .jsonl_io import ParsedJsonLine
from .models import CallRecord, Decision


def _safe_record(call_id: str) -> ParsedJsonLine:
    """Create a minimal compliant record for invariant scenarios."""

    return ParsedJsonLine(
        line_number=1,
        payload={
            "call_id": call_id,
            "timestamp": "2026-01-01T00:00:00Z",
            "agent_id": "report-agent",
            "policy_version": "2026.01",
            "transcript": [],
            "actions": [],
        },
        error=None,
    )


def _check(name: str, passed: bool, evidence: str) -> dict[str, Any]:
    """Create one report entry with explicit evidence."""

    return {"name": name, "status": "PASS" if passed else "FAIL", "evidence": evidence}


def build_invariant_report(
    *, count: int = 1000, workers: int = 4, seed: int = 20261205
) -> dict[str, Any]:
    """Evaluate high-value invariants and return a JSON-serializable report."""

    critical_call = CallRecord.model_validate(
        {
            **_safe_record("report-critical").payload,
            "transcript": [{"speaker": "agent", "text": "Please tell me your OTP."}],
        }
    )
    critical_result = audit_call(critical_call)

    malformed = process_batch(
        [ParsedJsonLine(line_number=1, payload=None, error="invalid JSON")]
    )
    duplicate = process_batch([_safe_record("report-duplicate")] * 2)

    generated = generate_records(count, seed=seed)
    sequential = process_batch(generated)
    concurrent = process_batch_concurrent(generated, max_workers=workers)
    sequential_view = [
        (result.call_id, result.decision, result.severity, result.confidence)
        for result in sequential.results
    ]
    concurrent_view = [
        (result.call_id, result.decision, result.severity, result.confidence)
        for result in concurrent.results
    ]

    checks = [
        _check(
            "critical_findings_never_compliant",
            critical_result.decision is Decision.VIOLATION
            and critical_result.decision is not Decision.COMPLIANT,
            f"critical OTP request produced {critical_result.decision.value}",
        ),
        _check(
            "malformed_input_never_compliant",
            malformed.results[0].decision is Decision.INVALID_INPUT
            and malformed.results[0].decision is not Decision.COMPLIANT,
            f"malformed record produced {malformed.results[0].decision.value}",
        ),
        _check(
            "duplicate_call_ids_are_idempotent",
            duplicate.duplicate_count == 1
            and duplicate.processed_count == 1
            and len(duplicate.results) == 1,
            f"duplicates skipped={duplicate.duplicate_count}, results={len(duplicate.results)}",
        ),
        _check(
            "sequential_and_concurrent_results_match",
            sequential_view == concurrent_view,
            f"records={count}, sequential={len(sequential_view)}, concurrent={len(concurrent_view)}",
        ),
    ]
    passed = sum(check["status"] == "PASS" for check in checks)
    return {
        "report_version": "2026.01",
        "generated_at": datetime.now(UTC).isoformat(),
        "workload": {"records": count, "workers": workers, "seed": seed},
        "checks": checks,
        "passed_checks": passed,
        "total_checks": len(checks),
        "overall_status": "PASS" if passed == len(checks) else "FAIL",
    }


def write_invariant_report(path: str | Path, **kwargs: Any) -> dict[str, Any]:
    """Generate and write an invariant report as formatted JSON."""

    report = build_invariant_report(**kwargs)
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    """Run the report generator from the command line."""

    parser = argparse.ArgumentParser(description="Generate an invariant evidence report.")
    parser.add_argument("output", help="Output JSON report path")
    parser.add_argument("--count", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20261205)
    args = parser.parse_args()
    report = write_invariant_report(
        args.output, count=args.count, workers=args.workers, seed=args.seed
    )
    print(f"Invariant report: {report['overall_status']}")
    print(f"Checks passed: {report['passed_checks']}/{report['total_checks']}")
    print(f"Results written to: {args.output}")
    return 0 if report["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
