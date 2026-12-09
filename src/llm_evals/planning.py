"""How many test cases do you need? Answer before writing them.

All formulas use the normal approximation at the given confidence level and
are standard results; they are here so the answer is one command away.
"""

from __future__ import annotations

import math
from statistics import NormalDist


def _z(confidence: float) -> float:
    return NormalDist().inv_cdf(1 - (1 - confidence) / 2)


def n_for_pass_rate(expected_rate: float = 0.5, margin: float = 0.05, confidence: float = 0.95) -> int:
    """Cases needed to measure a pass rate within +/- margin.
    Use expected_rate=0.5 when you have no idea (the worst case)."""
    return math.ceil(_z(confidence) ** 2 * expected_rate * (1 - expected_rate) / margin**2)


def n_for_mean(std_dev: float, margin: float, confidence: float = 0.95) -> int:
    """Cases needed to measure an average score within +/- margin, given the
    standard deviation seen in a small pilot run."""
    return math.ceil((_z(confidence) * std_dev / margin) ** 2)


def n_for_zero_failures(max_failure_rate: float, confidence: float = 0.95) -> int:
    """Clean cases needed to claim a guardrail fails less than max_failure_rate.

    With zero failures in n cases, the upper confidence bound on the failure
    rate is 1 - (1 - confidence)^(1/n), roughly 3/n at 95% (the rule of three).
    """
    return math.ceil(math.log(1 - confidence) / math.log(1 - max_failure_rate))


def zero_failure_upper_bound(n: int, confidence: float = 0.95) -> float:
    """Largest failure rate still consistent with seeing 0 failures in n cases."""
    return 1 - (1 - confidence) ** (1 / n) if n else 1.0


def n_for_paired_difference(
    std_dev_of_differences: float, min_effect: float, confidence: float = 0.95, power: float = 0.8
) -> int:
    """Paired cases needed to detect a change of min_effect between two
    versions run on the same cases. std_dev_of_differences comes from a pilot
    (for pass/fail, sqrt(share of cases whose outcome changed) is a fair guess)."""
    z_beta = NormalDist().inv_cdf(power)
    return math.ceil(((_z(confidence) + z_beta) * std_dev_of_differences / min_effect) ** 2)
