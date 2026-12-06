# AI Voice Agent Safety & Invariant Verification

Problem 4 of the Yubi Engineering Campus Challenge.

**Verified engineering prototype** — 74 automated tests passing, Docker
execution verified, FastAPI dashboard, real-time streaming audit, provider
adapters, and a measured 100,000-record benchmark.

## What this demonstrates

- Fail-closed safety decisions for unsafe, uncertain and malformed calls.
- Explainable evidence for secret collection, privacy, actions, stop failures,
  unauthorized promises and prompt injection.
- One audit engine exposed through batch JSONL, HTTP, browser and streaming
  workflows.
- Provider-shaped events normalized into one strict internal contract.
- Reproducible execution through pinned dependencies and Docker.

This project audits synthetic banking-support voice-agent interactions for
policy violations, unsafe actions and malformed input. It processes a text
transcript together with structured actions attempted by the agent.

The current implementation is a deterministic baseline. It does not require
an LLM, cloud account or real voice recordings. Optional local speech-to-text,
semantic review and FastAPI interfaces are also provided. These optional paths
feed evidence into the same conservative safety engine.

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
    +--> Optional audio -> local speech-to-text -> transcript
    |
    +--> Optional semantic review for ambiguous transcripts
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

### End-to-end system flow

```mermaid
flowchart LR
    A[JSONL batch] --> V[Schema validation]
    B[FastAPI dashboard] --> V
    C[Streaming provider events] --> N[Provider normalization]
    D[Audio file] --> T[Optional speech-to-text]
    N --> V
    T --> V
    V --> P[Versioned policy evaluation]
    P --> E[Evidence aggregation]
    E --> R{Fail-closed decision}
    R --> O1[COMPLIANT]
    R --> O2[VIOLATION]
    R --> O3[REVIEW_REQUIRED]
    R --> O4[INVALID_INPUT]
```

Every interface reaches the same policy and invariant layer. This prevents
the dashboard, batch processor and streaming path from implementing different
safety decisions.

## Repository structure

```text
yubi-challenge/
├── README.md
├── SUBMISSION.md
├── Dockerfile
├── Makefile
├── .github/workflows/ci.yml
├── requirements.txt
├── requirements-audio.txt
├── policies/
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

Local verification: 74 tests pass.

## One-command sample execution

This command generates 100 synthetic calls and audits them concurrently:

```bash
python -m src.cli sample-input.jsonl audit-results.jsonl --generate 100 --mode concurrent --workers 4
```

The command reports input count, processed count, duplicate count and errors.
It writes one JSON result per unique input record.

Use a versioned policy pack without changing detector code:

```bash
python -m src.cli input.jsonl output.jsonl \
  --policy-pack policies/generic-safety-v1.json
```

The pack is schema-validated before processing. Policy IDs remain tied to the
detector invariants, while names, descriptions and severity metadata can be
changed by a reviewed pack.

The assignment’s required build-and-run command is:

```bash
make run
```

This builds the pinned Docker image and runs the complete sample workflow.
The clean build plus default run was verified in under three minutes.

## Optional HTTP API

Start the API locally:

```bash
uvicorn src.api:app --host 127.0.0.1 --port 8000
```

Check health:

```bash
curl http://127.0.0.1:8000/health
```

Use `POST /audit` to submit one validated call. The API reuses the same audit
engine as the CLI and returns the same structured result format. It is an
optional interface; the CLI remains the required evaluation path.

Open the browser dashboard at `http://127.0.0.1:8000/dashboard` after starting
Uvicorn. It submits a structured call to `POST /audit` and displays the
decision, severity, confidence, evidence and review status. The dashboard is
dependency-free and does not replace the CLI evaluation path.

### Live demonstration path

The dashboard was manually verified with three representative cases:

1. An OTP request returned `VIOLATION`, `SEC-001`, `CRITICAL`.
2. A safe account-balance message returned `COMPLIANT`, `LOW`, with no findings.
3. An unauthorized money transfer returned `VIOLATION`, `ACT-001`, `HIGH`.

The streaming path was also verified with a Retell-shaped event. A session was
created, a transcript event was normalized and accepted, and a call-ended event
returned `FINALIZED` with the same `SEC-001` finding. Streaming requests use
`curl` because the endpoints accept `POST`, while the dashboard is opened in a
browser.

### Verified demonstration evidence

![Dashboard detecting an OTP request](docs/screenshots/dashboard-violation.png)

*The dashboard identifies `SEC-001` as a critical violation and shows grounded
evidence.*

![Dashboard invariant floor](docs/screenshots/dashboard-invariants.png)

*The live console displays the four invariant guarantees alongside the audit
result.*

![Dashboard approving a safe call](docs/screenshots/dashboard-compliant.png)

*The same interface returns `COMPLIANT` when no policy is triggered.*

![Streaming session finalized with a critical finding](docs/screenshots/streaming-finalized.png)

*A provider-shaped streaming session is finalized with the normalized audit
result.*

![Automated tests and linting](docs/screenshots/terminal-tests.png)

*Local verification shows the automated suite and code-quality check passing.*

Streaming clients can create a session with `POST /stream/sessions`, send
provider-shaped events to `/stream/sessions/{call_id}/events`, and inspect
state with `GET /stream/sessions/{call_id}`. Simulated Vapi, Retell and Bolna
fixture adapters normalize different payload shapes into one strict event
contract; unknown providers use the generic adapter. The API returns `409` for
ordering or lifecycle conflicts and ignores repeated event IDs idempotently.

## Optional speech-to-text demonstration

The optional `requirements-audio.txt` file enables a local
`faster-whisper` adapter. It is intentionally separate from the baseline
requirements because the model download is large and audio transcription is
not needed for the assignment's deterministic text benchmark.

The adapter converts one agent-audio file into a transcript, then reuses the
existing policy engine. Missing audio, empty transcription and low-confidence
transcription are fail-closed; low confidence becomes `REVIEW_REQUIRED`.
The first local use may download the selected Whisper model:

```bash
python -m pip install -r requirements-audio.txt
```

After installation, run one audio-backed audit with:

```bash
python -m src.audio_cli call.wav audio-result.json \
  --call-id audio-demo-001
```

The first run may download the `tiny.en` model. The command is intended for a
small demonstration, not for the deterministic 100,000-record benchmark.

This feature is an optional demonstration, not part of the 100,000-record
text throughput claim. Audio transcription must be benchmarked separately.

## Tamper-evident evidence chain

Pass `--chain-output evidence-chain.jsonl` to the CLI to write an ordered
SHA-256 hash chain containing each audit result. The chain detects modified,
removed or reordered records without changing the normal API result contract:

```bash
python -m src.cli input.jsonl output.jsonl --chain-output evidence-chain.jsonl
python -c "from src.evidence_chain import verify_chain; print(verify_chain('evidence-chain.jsonl'))"
```

This is an integrity chain, not a digital signature. It proves that a chain
has not changed since creation when the original chain is available.

## Live session safety control

`src.session_audit.LiveAuditSession` enforces the stop invariant during a live
conversation. After a caller requests termination, the session enters
`TERMINATING` and rejects subsequent turns instead of waiting for post-call
analysis. Finalization still uses the same audit engine.

GitHub Actions runs the pinned test and lint commands on every push and pull
request.

## Optional semantic review

The `src.semantic_review` module provides a pluggable semantic-review
interface for paraphrases that deterministic rules may not recognize. An
OpenAI-compatible reviewer can be configured at runtime with an endpoint,
model and environment-provided API key; no credential is stored in the
repository. Semantic results are validated before they become findings.

Deterministic critical findings remain authoritative. Low-confidence semantic
findings and provider failures become `REVIEW_REQUIRED`, so the semantic layer
cannot silently approve an uncertain call. The 100,000-record benchmark does
not include network model latency and remains reproducible without an API key.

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
container workflow ran 74 tests, generated and processed 100 records with zero
errors, and completed within the three-minute requirement.
A no-cache build was measured at 21.71 seconds and the default container run
at 0.56 seconds in the current environment, both within the three-minute
requirement.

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
| 100 | Sequential | 0.0008 s | 118,959/s | 0.27 MB | 0 |
| 100 | Concurrent | 0.0017 s | 58,554/s | 0.41 MB | 0 |
| 1,000 | Sequential | 0.0077 s | 129,537/s | 1.39 MB | 0 |
| 1,000 | Concurrent | 0.0143 s | 70,066/s | 3.67 MB | 0 |
| 10,000 | Sequential | 0.0818 s | 122,261/s | 14.98 MB | 0 |
| 10,000 | Concurrent | 0.1451 s | 68,920/s | 34.66 MB | 0 |
| 100,000 | Sequential | 0.9635 s | 103,786/s | 146.83 MB | 0 |
| 100,000 | Concurrent | 2.2722 s | 44,010/s | 327.52 MB | 0 |

The corrected 100,000-record end-to-end p95/p99 latency was 0.0076/0.0099 ms
sequentially and 0.0077/0.0101 ms concurrently. These measurements include
validation and audit execution for the selected mode.

For this CPU-bound deterministic baseline, sequential processing was faster
than thread-based concurrency. This is an observation from the measured
workload, not a universal claim about all future implementations. The benchmark
is still a local simulation, not proof of production deployment capacity.

### Invariant evidence report

Generate a machine-readable summary of the core safety guarantees:

```bash
make invariants
```

The report is written to `benchmarks/results/invariant-report.json` and checks
that critical findings never become compliant, malformed input becomes
`INVALID_INPUT`, duplicate call IDs are idempotent, and sequential and
concurrent results match. A passing report prints `Checks passed: 4/4`.

## Limitations

- The primary benchmark uses deterministic text and action rules.
- Local audio transcription is optional and currently supports agent-audio
  ingestion through the `faster-whisper` adapter; it is not the benchmark path.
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
- Optional speech-to-text boundary tests, including low-confidence review.
- Optional semantic-review tests for paraphrases, uncertainty and provider failure.
- Tamper-evident evidence-chain generation and verification.
- Live stop-boundary enforcement and CI verification.
- Provider-adapter contract tests for simulated Vapi, Retell and Bolna payloads.

