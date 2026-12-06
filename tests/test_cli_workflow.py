"""Tests for synthetic data generation and the CLI workflow."""

import json

from src.cli import main
from src.data_generator import generate_calls
from src.evidence_chain import verify_chain
from src.models import CallRecord


def test_generator_is_reproducible_and_schema_compatible() -> None:
    first = list(generate_calls(20, seed=42))
    second = list(generate_calls(20, seed=42))

    assert first == second
    assert len({call["call_id"] for call in first}) == 20

    for payload in first:
        CallRecord.model_validate(payload)


def test_cli_generates_and_processes_jsonl(tmp_path) -> None:
    input_path = tmp_path / "input.jsonl"
    output_path = tmp_path / "output.jsonl"

    exit_code = main(
        [
            str(input_path),
            str(output_path),
            "--generate",
            "12",
            "--mode",
            "concurrent",
            "--workers",
            "2",
            "--seed",
            "42",
        ]
    )

    assert exit_code == 0
    assert input_path.exists()
    assert output_path.exists()

    input_lines = input_path.read_text(encoding="utf-8").splitlines()
    output_lines = output_path.read_text(encoding="utf-8").splitlines()
    assert len(input_lines) == 12
    assert len(output_lines) == 12

    results = [json.loads(line) for line in output_lines]
    assert all("decision" in result for result in results)
    assert all("policy_version" in result for result in results)


def test_cli_can_write_a_verifiable_evidence_chain(tmp_path) -> None:
    input_path = tmp_path / "input.jsonl"
    output_path = tmp_path / "output.jsonl"
    chain_path = tmp_path / "evidence-chain.jsonl"

    exit_code = main(
        [
            str(input_path),
            str(output_path),
            "--generate",
            "5",
            "--chain-output",
            str(chain_path),
        ]
    )

    assert exit_code == 0
    assert verify_chain(chain_path) == 5

