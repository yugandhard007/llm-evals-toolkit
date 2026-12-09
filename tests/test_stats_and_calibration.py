import math

import numpy as np
import pytest

from llm_evals.calibration import agreement, corrected_pass_rate
from llm_evals.stats import bootstrap_ci, compare_paired, mcnemar_exact


def test_bootstrap_ci_contains_mean_and_narrows_with_n():
    small = bootstrap_ci([1, 0] * 10)
    large = bootstrap_ci([1, 0] * 500)
    assert small.low <= 0.5 <= small.high
    assert (large.high - large.low) < (small.high - small.low)


def test_mcnemar_matches_known_values():
    assert mcnemar_exact(0, 0) == 1.0
    # 0 vs 6 discordant pairs: 2 * (1/2)^6 = 0.03125
    assert math.isclose(mcnemar_exact(0, 6), 0.03125)
    assert mcnemar_exact(3, 3) == 1.0


def test_compare_paired_counts_discordant_pairs():
    a = [True, True, False, False, True]
    b = [True, False, True, True, True]
    c = compare_paired(a, b)
    assert (c.a_only, c.b_only) == (1, 2)
    assert math.isclose(c.diff.mean, 0.2)


def test_agreement_and_kappa():
    human = {"1": True, "2": True, "3": False, "4": False}
    judge = {"1": True, "2": False, "3": False, "4": False}
    a = agreement(human, judge)
    assert (a.tp, a.fn, a.tn, a.fp) == (1, 1, 2, 0)
    assert a.tpr == 0.5 and a.tnr == 1.0
    assert math.isclose(a.kappa, 0.5)


def test_perfect_judge_needs_no_correction():
    human = {str(i): i % 2 == 0 for i in range(20)}
    est = corrected_pass_rate([True] * 7 + [False] * 3, human, dict(human))
    assert math.isclose(est.mean, 0.7)


def test_correction_recovers_true_rate_from_lenient_judge():
    # Judge passes 90% of good answers and 30% of bad ones (TNR 0.7).
    rng = np.random.default_rng(1)
    truth = rng.random(4000) < 0.6
    judge_pass = np.where(truth, rng.random(4000) < 0.9, rng.random(4000) < 0.3)
    labelled = {str(i): bool(truth[i]) for i in range(1000)}
    judged = {str(i): bool(judge_pass[i]) for i in range(1000)}
    est = corrected_pass_rate(list(judge_pass[1000:]), labelled, judged, n_boot=1000)
    raw = judge_pass[1000:].mean()
    true_rate = truth[1000:].mean()
    assert raw - true_rate > 0.05  # the raw judge rate is biased upward
    assert est.low <= true_rate <= est.high
    assert abs(est.mean - true_rate) < abs(raw - true_rate)


def test_agreement_needs_overlap():
    with pytest.raises(ValueError):
        agreement({"1": True}, {"2": True})


def test_planning_formulas():
    from llm_evals.planning import (
        n_for_paired_difference,
        n_for_pass_rate,
        n_for_zero_failures,
        zero_failure_upper_bound,
    )

    assert n_for_pass_rate(0.5, 0.05) == 385
    assert n_for_pass_rate(0.9, 0.05) == 139
    assert 295 <= n_for_zero_failures(0.01) <= 300  # exact version of the rule of three
    assert abs(zero_failure_upper_bound(300) - 0.01) < 0.001
    assert n_for_paired_difference(0.3, 0.05) == 283


def test_two_proportion_z_pilot_example():
    from llm_evals.stats import two_proportion_z

    z, p = two_proportion_z(50, 100, 58, 100)
    assert abs(z - 1.135) < 0.01 and abs(p - 0.256) < 0.01  # 8 points on 100 each is not significant
