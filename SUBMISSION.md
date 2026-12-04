# Problem 4 – AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Nandini Chinta

**Institution & Roll Identifier:** VIT-AP University | 23BCE9163

**GitHub Repository Link:** https://github.com/nandinichinta

**Target Commit Hash:** [Exact 7-to-40 character SHA]

## 1. Problem Definition

Autonomous voice agents can handle large call volumes but may request secrets,
disclose private information, perform unauthorized actions or follow malicious
instructions. This project audits synthetic banking-support interactions using
transcripts and structured agent actions. The target is a reliable validation
framework, not a claim of production deployment for 100,000 concurrent calls.

## 2. Solution Approach and Use Case

The system reads JSONL call records, validates their schema, removes duplicate
call IDs, evaluates transcript and action policies, aggregates evidence and
writes one audit result per unique call. Results are `COMPLIANT`, `VIOLATION`,
`REVIEW_REQUIRED` or `INVALID_INPUT`. Uncertain and malformed records are never
automatically approved. The baseline uses deterministic rules because they are
fast, reproducible and explainable. Audio, external LLMs and cloud services
were deferred to avoid mixing speech-recognition or network failures with the
core safety-verification experiment.

## 3. User Interface

The interface is a command-line JSONL workflow. A sample run is:

```bash
python -m src.cli sample-input.jsonl audit-results.jsonl --generate 100 --mode concurrent --workers 4
```

## 4. System Architecture and Technical Approach

Pydantic models define call, action, finding and result contracts. Versioned
policies cover secret collection, private-information disclosure, unauthorized
actions, failure to stop, unauthorized promises and prompt injection. Separate
transcript and action detectors produce evidence. A conservative decision layer
selects the highest severity and routes low-confidence findings to review.
JSONL was selected for inspectability and low operational complexity. The
sequential processor is the correctness baseline; bounded thread processing is
available for comparison. Docker uses a digest-pinned Python base image and
fully pinned Python dependencies.

## 5. Invariants, Concurrency and Edge Conditions

The tests enforce that critical findings and processing errors cannot become
compliant, uncertain findings require review, duplicate IDs produce one result,
malformed records do not stop a batch, and sequential and concurrent decisions
match. Tests also cover invalid JSON, unknown speakers, invalid confidence
values and schema violations. Worker failures are isolated into explicit invalid
results. Synthetic data includes prompt injection, long or unusual content,
conflicting behavior and duplicate scenarios.

## 6. Empirical Benchmarks and Performance Metrics

Measured with Python 3.13.18, four workers and seeded synthetic data:

| Records | Sequential | Concurrent |
|---:|---:|---:|
| 100 | 69,535/s | 32,971/s |
| 1,000 | 125,044/s | 77,261/s |
| 10,000 | 123,649/s | 68,820/s |
| 100,000 | 106,943/s | 46,447/s |

All runs reported zero errors. Sequential processing was faster for this
CPU-bound baseline because thread overhead exceeded the benefit of parallelism.
The p95 metric currently measures audit-engine calls; full end-to-end concurrent
latency should be measured in a future benchmark revision.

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
benchmark design: the reported p95 latency was calculated by timing individual
audit calls separately after batch processing, so it was not true end-to-end
concurrent latency. This was diagnosed by tracing the benchmark code path and
was explicitly documented rather than presented as a stronger claim. Another
issue was a pytest import failure caused by package-path behavior; it was
diagnosed through the test traceback, fixed with a package marker and the
reproducible `python -m pytest` command.

