"""How far can the judge be trusted?

An LLM judge is itself a classifier, so before its pass rates mean anything
we compare it with human labels on a sample of cases:

* TPR: of the responses a human marked good, how many the judge passed.
* TNR: of the responses a human marked bad, how many the judge failed.
* Cohen's kappa: agreement beyond chance (0 = chance, 1 = perfect).

Raw judge pass rates are biased whenever TPR or TNR is below 1. If the judge
passes good answers with rate TPR and bad answers with rate 1 - TNR, the
observed pass rate is  p_obs = theta * TPR + (1 - theta) * (1 - TNR),  so the
true pass rate is

    theta = (p_obs + TNR - 1) / (TPR + TNR - 1)

`corrected_pass_rate` applies this and puts a bootstrap interval around it
that includes the uncertainty from the (usually small) labelled set.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .stats import Estimate


@dataclass
class JudgeAgreement:
    n: int
    tp: int
    fn: int
    tn: int
    fp: int

    @property
    def tpr(self) -> float:
        return self.tp / max(self.tp + self.fn, 1)

    @property
    def tnr(self) -> float:
        return self.tn / max(self.tn + self.fp, 1)

    @property
    def accuracy(self) -> float:
        return (self.tp + self.tn) / max(self.n, 1)

    @property
    def kappa(self) -> float:
        n = max(self.n, 1)
        po = (self.tp + self.tn) / n
        p_judge_pass = (self.tp + self.fp) / n
        p_human_pass = (self.tp + self.fn) / n
        pe = p_judge_pass * p_human_pass + (1 - p_judge_pass) * (1 - p_human_pass)
        return 0.0 if pe == 1 else (po - pe) / (1 - pe)

    def summary(self) -> dict[str, float]:
        return {
            "n": self.n,
            "tpr": round(self.tpr, 3),
            "tnr": round(self.tnr, 3),
            "accuracy": round(self.accuracy, 3),
            "kappa": round(self.kappa, 3),
        }


def agreement(human: dict[str, bool], judge: dict[str, bool]) -> JudgeAgreement:
    ids = sorted(set(human) & set(judge))
    if not ids:
        raise ValueError("no case ids in common between human labels and judge verdicts")
    h = np.array([human[i] for i in ids])
    j = np.array([judge[i] for i in ids])
    return JudgeAgreement(
        n=len(ids),
        tp=int((h & j).sum()),
        fn=int((h & ~j).sum()),
        tn=int((~h & ~j).sum()),
        fp=int((~h & j).sum()),
    )


def _correct(p_obs: float, tpr: float, tnr: float) -> float:
    denom = tpr + tnr - 1
    if denom <= 0:  # judge no better than chance: the correction is undefined
        return float("nan")
    return float(np.clip((p_obs + tnr - 1) / denom, 0.0, 1.0))


def corrected_pass_rate(
    judge_passes: list[bool],
    human: dict[str, bool],
    judge_on_labelled: dict[str, bool],
    n_boot: int = 5000,
    alpha: float = 0.05,
    seed: int = 0,
) -> Estimate:
    """Bias-corrected pass rate for a run graded by the judge.

    judge_passes: the judge's verdicts on the run being reported.
    human / judge_on_labelled: human labels and judge verdicts on the
    labelled calibration set, keyed by case id.
    """
    ids = sorted(set(human) & set(judge_on_labelled))
    h = np.array([human[i] for i in ids])
    j = np.array([judge_on_labelled[i] for i in ids])
    run = np.asarray(judge_passes, dtype=bool)
    agree = agreement(human, judge_on_labelled)
    point = _correct(run.mean(), agree.tpr, agree.tnr)

    rng = np.random.default_rng(seed)
    pos, neg = np.where(h)[0], np.where(~h)[0]
    draws = []
    for _ in range(n_boot):
        p_obs = rng.choice(run, size=run.size).mean()
        tpr = j[rng.choice(pos, size=pos.size)].mean() if pos.size else 1.0
        tnr = (~j[rng.choice(neg, size=neg.size)]).mean() if neg.size else 1.0
        draws.append(_correct(p_obs, tpr, tnr))
    draws = np.array(draws)
    draws = draws[~np.isnan(draws)]
    if draws.size == 0 or np.isnan(point):
        return Estimate(float("nan"), float("nan"), float("nan"), int(run.size))
    lo, hi = np.quantile(draws, [alpha / 2, 1 - alpha / 2])
    return Estimate(point, float(lo), float(hi), int(run.size))
