"""Small-sample statistics for eval results.

Eval sets are usually small (tens to a few hundred cases), so a pass rate
without an interval is misleading. Everything here is non-parametric and
needs only numpy.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import comb

import numpy as np


@dataclass
class Estimate:
    mean: float
    low: float
    high: float
    n: int

    def fmt(self, pct: bool = True) -> str:
        if pct:
            return f"{self.mean:.1%} [{self.low:.1%}, {self.high:.1%}]"
        return f"{self.mean:.3f} [{self.low:.3f}, {self.high:.3f}]"


def bootstrap_ci(values, n_boot: int = 5000, alpha: float = 0.05, seed: int = 0) -> Estimate:
    x = np.asarray(values, dtype=float)
    if x.size == 0:
        return Estimate(float("nan"), float("nan"), float("nan"), 0)
    rng = np.random.default_rng(seed)
    means = rng.choice(x, size=(n_boot, x.size), replace=True).mean(axis=1)
    lo, hi = np.quantile(means, [alpha / 2, 1 - alpha / 2])
    return Estimate(float(x.mean()), float(lo), float(hi), int(x.size))


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the discordant pair counts.

    b = cases A passed and B failed, c = cases B passed and A failed.
    """
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, p)


@dataclass
class PairedComparison:
    n: int
    pass_rate_a: float
    pass_rate_b: float
    diff: Estimate  # B minus A, with a paired bootstrap interval
    a_only: int  # A passed, B failed
    b_only: int  # B passed, A failed
    p_value: float  # exact McNemar


def compare_paired(passed_a: list[bool], passed_b: list[bool], seed: int = 0) -> PairedComparison:
    """Compare two runs on the same cases. Pairing removes case difficulty
    from the noise, so it detects smaller real changes than comparing two
    independent pass rates."""
    a = np.asarray(passed_a, dtype=float)
    b = np.asarray(passed_b, dtype=float)
    if a.shape != b.shape:
        raise ValueError("runs must cover the same cases in the same order")
    diff = bootstrap_ci(b - a, seed=seed)
    a_only = int(((a == 1) & (b == 0)).sum())
    b_only = int(((a == 0) & (b == 1)).sum())
    return PairedComparison(
        n=int(a.size),
        pass_rate_a=float(a.mean()),
        pass_rate_b=float(b.mean()),
        diff=diff,
        a_only=a_only,
        b_only=b_only,
        p_value=mcnemar_exact(a_only, b_only),
    )


def two_proportion_z(successes_a: int, n_a: int, successes_b: int, n_b: int) -> tuple[float, float]:
    """Two-sided z-test for a difference in success rates between two
    independent groups (e.g. a pilot's control and treatment). Returns (z, p).
    Use compare_paired instead when both versions ran on the same cases."""
    from statistics import NormalDist

    p_pool = (successes_a + successes_b) / (n_a + n_b)
    se = (p_pool * (1 - p_pool) * (1 / n_a + 1 / n_b)) ** 0.5
    if se == 0:
        return 0.0, 1.0
    z = (successes_b / n_b - successes_a / n_a) / se
    return z, 2 * (1 - NormalDist().cdf(abs(z)))
