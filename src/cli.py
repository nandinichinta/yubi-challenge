"""Command-line entry point for the safety auditor."""

import argparse
from pathlib import Path

from .batch_processor import process_jsonl_file
from .concurrent_processor import process_batch_concurrent
from .data_generator import write_sample_jsonl
from .evidence_chain import write_evidence_chain
from .jsonl_io import read_jsonl, write_results
from .policies import load_policy_pack


def _build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""

    parser = argparse.ArgumentParser(
        description="Audit synthetic voice-agent calls from JSONL input."
    )
    parser.add_argument("input", type=Path, help="Input JSONL file")
    parser.add_argument("output", type=Path, help="Output audit-results JSONL file")
    parser.add_argument(
        "--mode",
        choices=("sequential", "concurrent"),
        default="sequential",
        help="Processing mode (default: sequential)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Concurrent worker count (default: 4)",
    )
    parser.add_argument(
        "--generate",
        type=int,
        metavar="COUNT",
        help="Generate COUNT synthetic calls before auditing",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=20261205,
        help="Synthetic-data seed (default: 20261205)",
    )
    parser.add_argument(
        "--chain-output",
        type=Path,
        help="Optional tamper-evident audit-chain JSONL output",
    )
    parser.add_argument(
        "--policy-pack",
        type=Path,
        help="Optional versioned JSON policy pack",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command-line audit workflow."""

    parser = _build_parser()
    args = parser.parse_args(argv)
    policy_catalog = load_policy_pack(args.policy_pack) if args.policy_pack else None

    if args.generate is not None:
        if args.generate < 1:
            parser.error("--generate must be at least 1")
        write_sample_jsonl(args.input, args.generate, seed=args.seed)

    if args.mode == "sequential":
        summary = process_jsonl_file(args.input, args.output, policy_catalog)
    else:
        summary = process_batch_concurrent(
            read_jsonl(args.input),
            max_workers=args.workers,
            policy_catalog=policy_catalog,
        )
        write_results(args.output, summary.results)

    if args.chain_output is not None:
        write_evidence_chain(args.chain_output, summary.results)

    print(f"Input records: {summary.input_count}")
    print(f"Processed records: {summary.processed_count}")
    print(f"Duplicates skipped: {summary.duplicate_count}")
    print(f"Errors: {summary.error_count}")
    print(f"Results written to: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

