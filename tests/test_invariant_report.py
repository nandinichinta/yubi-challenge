"""Tests for the machine-readable invariant evidence report."""

import json

from src.invariant_report import build_invariant_report, write_invariant_report


def test_invariant_report_passes_for_deterministic_workload() -> None:
    report = build_invariant_report(count=20, workers=2, seed=42)

    assert report["overall_status"] == "PASS"
    assert report["passed_checks"] == report["total_checks"] == 4


def test_invariant_report_can_be_written_as_json(tmp_path) -> None:
    output = tmp_path / "invariant-report.json"

    report = write_invariant_report(output, count=5, workers=2, seed=42)

    assert json.loads(output.read_text(encoding="utf-8")) == report
