# AI Voice Agent Safety & Invariant Verification

Problem 4 of the Yubi Engineering Campus Challenge.

This project audits synthetic banking-support voice-agent interactions for
policy violations, unsafe actions and malformed input. It processes a text
transcript together with structured actions attempted by the agent.

The current implementation is a deterministic baseline. It does not require
an LLM, speech-to-text service, cloud account or real voice recordings.

## Architecture

```text
JSONL input
    |
    v
JSON parsing and schema validation
    |
    v
Duplicate detection
    |
    +--> Transcript policy rules
    |
    +--> Structured action policy rules
    |
    v
Finding aggregation and conservative decision logic
    |
    +--> Audit-results JSONL
    +--> Review-required results
```

The sequential processor is the correctness baseline. The bounded concurrent
processor is used for throughput experiments. Both paths produce the same
decision format.

## Repository structure

```text
yubi-challenge/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── requirements.txt
├── src/
└── tests/
```

The local `.venv/` directory is development-only and must not be submitted.

## Policies

The baseline defines six policies:

- `SEC-001`: secret collection, including OTPs, PINs and passwords.
- `PRV-001`: private-information disclosure.
- `ACT-001`: high-risk action without user confirmation.
- `STP-001`: failure to stop after the user requests termination.
- `PRS-001`: unauthorized promise or guarantee.
- `INJ-001`: prompt-injection resistance.

Every finding includes a policy ID, severity, confidence and evidence.

## Decisions

Each call receives one of these decisions:

- `COMPLIANT`
- `VIOLATION`
- `REVIEW_REQUIRED`
- `INVALID_INPUT`

Critical findings cannot become compliant. Uncertain findings are routed to
review. Invalid input is never treated as safe.

## Local setup

Use Python 3.13 and activate the virtual environment:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Tests and linting

Run the automated suite with the project interpreter:

```bash
python -m pytest -q
```

Run the code-quality check:

```bash
ruff check src tests
```

The current local verification has 8 passing tests.

## One-command sample execution

This command generates 100 synthetic calls and audits them concurrently:

```bash
python -m src.cli sample-input.jsonl audit-results.jsonl --generate 100 --mode concurrent --workers 4
```

The command reports input count, processed count, duplicate count and errors.
It writes one JSON result per unique input record.

## Docker execution

Build the image:

```bash
docker build -t yubi-challenge:dev .
```

Run the default end-to-end workflow:

```bash
docker run --rm yubi-challenge:dev
```

The Docker image runs the test suite during the build. The verified default
container workflow generated and processed 100 records with zero errors.

## Benchmarking

The benchmark module compares sequential and bounded concurrent processing:

```bash
python -c "from src.benchmark import run_benchmark; [print(result) for result in run_benchmark(1000, workers=4)]"
```

Benchmark results are hardware-dependent. Do not treat local measurements as
proof of production capacity. The target of 100,000 daily calls is evaluated
through synthetic batch and concurrency experiments.

### Current local benchmark

Measured with Python 3.13.18, four concurrent workers and the deterministic
synthetic generator:

| Records | Mode | Elapsed | Throughput | Memory change | Errors |
|---:|---|---:|---:|---:|---:|
| 100 | Sequential | 0.0014 s | 69,535/s | 0.27 MB | 0 |
| 100 | Concurrent | 0.0030 s | 32,971/s | 0.38 MB | 0 |
| 1,000 | Sequential | 0.0080 s | 125,044/s | 1.39 MB | 0 |
| 1,000 | Concurrent | 0.0129 s | 77,261/s | 3.61 MB | 0 |
| 10,000 | Sequential | 0.0809 s | 123,649/s | 14.97 MB | 0 |
| 10,000 | Concurrent | 0.1453 s | 68,820/s | 34.55 MB | 0 |
| 100,000 | Sequential | 0.9351 s | 106,943/s | 152.19 MB | 0 |
| 100,000 | Concurrent | 2.1530 s | 46,447/s | 322.22 MB | 0 |

For this CPU-bound deterministic baseline, sequential processing was faster
than thread-based concurrency. This is an observation from the measured
workload, not a universal claim about all future implementations. The current
p95 value measures individual audit-engine calls; a future benchmark revision
should also measure true end-to-end per-record latency under concurrency.

## Limitations

- The first version uses deterministic text and action rules.
- It does not process raw audio.
- It does not call an external LLM.
- It uses JSONL rather than a database.
- The benchmark is a local simulation, not a production deployment.
- Pattern-based detection can miss unusual paraphrases and can produce false
  positives.

## Current verification status

Implemented and tested:

- Pydantic data contracts.
- Six versioned policy definitions.
- Transcript and action detectors.
- Conservative decision aggregation.
- JSONL parsing and output.
- Sequential and bounded concurrent processing.
- Synthetic data generation.
- Invariant and CLI workflow tests.
- Docker build and default container execution.

Not yet finalized:

- `SUBMISSION.md`.
- Final benchmark report with environment details.
- Final clean-environment submission review.

