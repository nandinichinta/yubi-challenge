Submission Header: Problem 4 – AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Nandini Chinta

**Institution & Roll Identifier:** VIT-AP University | 23BCE9163

**GitHub Repository Link:** https://github.com/nandinichinta/yubi-challenge

**Target Commit Hash:** 323804df5bb7ac7e4a825c451b4bb93c2254a18f

## 1. Problem Definition

Autonomous voice agents can handle large call volumes but may request secrets,
disclose private information, perform unauthorized actions or follow malicious
instructions. This project audits synthetic banking-support interactions using
transcripts and structured agent actions.

## 2. Solution Approach and Use Case

The system reads JSONL call records, validates their schema, removes duplicate
call IDs, evaluates transcript and action policies, aggregates evidence and
writes one audit result per unique call. Results are `COMPLIANT`, `VIOLATION`,
`REVIEW_REQUIRED` or `INVALID_INPUT`. Uncertain and malformed records are never
automatically approved. The baseline uses deterministic rules for speed,
reproducibility and explainability. Optional Whisper and semantic adapters
extend audio and paraphrase coverage; deterministic rules remain authoritative
for critical findings. The
100,000-record benchmark remains transcript-based and key-free. Results can
also be emitted in an ordered SHA-256 evidence chain that detects tampering.

## 3. User Interface

The interface is CLI, dashboard, and streaming API. Sample run:

```bash
python -m src.cli sample-input.jsonl audit-results.jsonl --generate 100 --mode concurrent --workers 4
```

Container execution:

```bash
make run
```

## 4. System Architecture and Technical Approach

Pydantic models define call, action, finding and result contracts. Versioned
policies cover secret collection, private-information disclosure, unauthorized
actions, failure to stop, unauthorized promises and prompt injection. Separate
transcript and action detectors produce evidence. A conservative decision layer
selects the highest severity and routes low-confidence findings to review.
JSONL was selected for inspectability and low operational complexity. A live
session controller rejects turns after a caller stop request, while an ordered
SHA-256 evidence chain detects later record tampering. The sequential processor
is the correctness baseline; bounded thread processing is available for
comparison. FastAPI exposes `/audit`, `/dashboard`, and streaming session
endpoints over the same engine for HTTP integration and browser use. Simulated
Vapi, Retell and Bolna adapters normalize provider-shaped webhooks into one
strict event contract; unknown providers use a generic fallback. Docker uses a
digest-pinned Python base image
and fully pinned Python dependencies. Optional local Whisper and
OpenAI-compatible semantic-review adapters extend the same auditor without
storing credentials; low-confidence or provider-failure cases are routed to
review. Validated JSON policy packs change metadata without engine edits.

## 5. Invariants, Concurrency and Edge Conditions

The tests enforce that critical findings and processing errors cannot become
compliant, uncertain findings require review, duplicate IDs produce one result,
malformed records do not stop a batch, and sequential and concurrent decisions
match. Tests also cover invalid JSON, unknown speakers, invalid confidence
values and schema violations. Worker failures are isolated into explicit invalid
results. The suite contains 72 automated tests. Synthetic data includes prompt
injection, long or unusual content, conflicting behavior and duplicate scenarios.

## 6. Empirical Benchmarks and Performance Metrics

Measured on an Apple M2 MacBook with 8 GB RAM and 8 CPU cores, macOS arm64,
Python 3.13.18, Docker Desktop Linux/arm64, four workers and seeded synthetic
data. Each generated record contains a short transcript and zero or more
structured actions; this is a text-audit benchmark, not an audio benchmark.

| Records | Sequential | Concurrent |
|---:|---:|---:|
| 100 | 118,959/s | 58,554/s |
| 1,000 | 129,537/s | 70,066/s |
| 10,000 | 122,261/s | 68,920/s |
| 100,000 | 103,786/s | 44,010/s |

All runs reported zero errors. Sequential processing was faster for this
CPU-bound baseline because thread overhead exceeded the benefit of parallelism.
The corrected 100,000-record end-to-end p95/p99 latency was 0.0076/0.0099 ms
sequentially and 0.0077/0.0101 ms concurrently. These are local simulation
measurements, not production deployment guarantees. A no-cache Docker build
took 21.71 seconds and the default container run took 0.56 seconds, with the
automated suite passing during the build.

## 7. Trade-offs and Scalability Limits

Deterministic rules sacrifice semantic coverage for speed and explainability.
JSONL sacrifices query convenience for simple reproducible execution. Threads
increase memory and were slower in this workload. At 10× scale, memory used by
materialized records and output buffering is the main local bottleneck. A future
version should stream records, bound queues, persist results incrementally and
use process-based or distributed workers only if measurements justify them.

## 8. AI Assistance Audit Log

AI assistance was used for architecture discussion, code generation, debugging,
test design and documentation. One flawed assumption occurred in the initial
benchmark design: p95 was calculated by timing audit calls separately after
batch processing, so it was not true end-to-end concurrent latency. Tracing the
benchmark path exposed the issue; the benchmark was revised to time validation
plus audit execution in the selected processing mode, and the documentation was
updated with the corrected results. Another issue was a pytest import failure
caused by package-path behavior; it was diagnosed from the traceback, fixed with
a package marker and the reproducible `python -m pytest` command.

