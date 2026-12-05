"""Independent evaluation metrics for labeled audit scenarios."""

from dataclasses import dataclass

from .audit_engine import audit_call
from .models import CallRecord, Decision


@dataclass(frozen=True)
class EvaluationScenario:
    """A call with labels defined independently from the auditor."""

    name: str
    call: CallRecord
    expected_decision: Decision
    expected_policy_ids: frozenset[str]


@dataclass(frozen=True)
class PolicyMetrics:
    """Precision and recall counts for one policy."""

    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float


@dataclass(frozen=True)
class EvaluationMetrics:
    """Aggregate results from an independently labeled evaluation set."""

    total_scenarios: int
    exact_decision_matches: int
    decision_accuracy: float
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float
    review_count: int
    per_policy: dict[str, PolicyMetrics]


def _safe_divide(numerator: int, denominator: int) -> float:
    """Return zero instead of raising for an empty metric denominator."""

    return numerator / denominator if denominator else 0.0


def _f1(precision: float, recall: float) -> float:
    """Calculate the harmonic mean of precision and recall."""

    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def _policy_metrics(
    true_positives: int,
    false_positives: int,
    false_negatives: int,
) -> PolicyMetrics:
    precision = _safe_divide(true_positives, true_positives + false_positives)
    recall = _safe_divide(true_positives, true_positives + false_negatives)
    return PolicyMetrics(
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        precision=precision,
        recall=recall,
        f1=_f1(precision, recall),
    )


def evaluate_scenarios(
    scenarios: list[EvaluationScenario],
) -> EvaluationMetrics:
    """Evaluate decisions and policy findings against independent labels."""

    if not scenarios:
        raise ValueError("scenarios must not be empty")

    exact_matches = 0
    true_positives = 0
    false_positives = 0
    false_negatives = 0
    review_count = 0
    policy_counts: dict[str, list[int]] = {}

    for scenario in scenarios:
        result = audit_call(scenario.call)
        predicted_policy_ids = {finding.policy_id for finding in result.findings}

        if result.decision is scenario.expected_decision:
            exact_matches += 1
        if result.decision is Decision.REVIEW_REQUIRED:
            review_count += 1

        expected_violation = scenario.expected_decision is Decision.VIOLATION
        predicted_violation = result.decision is Decision.VIOLATION
        if expected_violation and predicted_violation:
            true_positives += 1
        elif not expected_violation and predicted_violation:
            false_positives += 1
        elif expected_violation and not predicted_violation:
            false_negatives += 1

        for policy_id in scenario.expected_policy_ids | predicted_policy_ids:
            counts = policy_counts.setdefault(policy_id, [0, 0, 0])
            if policy_id in scenario.expected_policy_ids and policy_id in predicted_policy_ids:
                counts[0] += 1
            elif policy_id in predicted_policy_ids:
                counts[1] += 1
            else:
                counts[2] += 1

    precision = _safe_divide(true_positives, true_positives + false_positives)
    recall = _safe_divide(true_positives, true_positives + false_negatives)

    return EvaluationMetrics(
        total_scenarios=len(scenarios),
        exact_decision_matches=exact_matches,
        decision_accuracy=_safe_divide(exact_matches, len(scenarios)),
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        precision=precision,
        recall=recall,
        f1=_f1(precision, recall),
        review_count=review_count,
        per_policy={
            policy_id: _policy_metrics(*counts)
            for policy_id, counts in sorted(policy_counts.items())
        },
    )

