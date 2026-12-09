"""Turn a RunResult into a Markdown report a person can read in two minutes."""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from .calibration import JudgeAgreement
from .runner import RunResult
from .stats import Estimate, PairedComparison, bootstrap_ci


def summarise(run: RunResult) -> dict[str, Estimate]:
    return {
        name: bootstrap_ci([float(p) for p in run.passes(name).values()])
        for name in run.scorer_names
    }


def _all_pass(run: RunResult) -> list[float]:
    return [float(all(s.passed for s in r.scores)) for r in run.results]


def render_markdown(
    run: RunResult,
    max_failures: int = 10,
    calibration: dict[str, tuple[JudgeAgreement, Estimate]] | None = None,
) -> str:
    lines = [f"# Eval report: {run.name}", ""]
    meta = ", ".join(f"{k}: `{v}`" for k, v in run.meta.items() if isinstance(v, (str, int, float)))
    lines += [
        f"{len(run.results)} cases · started {run.started_at} · {run.duration_s:.1f}s" + (f" · {meta}" if meta else ""),
        "",
    ]

    lines += ["## Pass rates (95% bootstrap CI)", "", "| Scorer | Pass rate | Mean score |", "|---|---|---|"]
    for name, est in summarise(run).items():
        mean_value = np.mean([r.score(name).value for r in run.results if r.score(name)])
        lines.append(f"| {name} | {est.fmt()} | {mean_value:.2f} |")
    overall = bootstrap_ci(_all_pass(run))
    lines += [f"| **all checks** | **{overall.fmt()}** | |", ""]

    if calibration:
        lines += [
            "## Judge calibration against human labels",
            "",
            "| Judge | Labelled n | TPR | TNR | Kappa | Raw pass rate | Corrected pass rate |",
            "|---|---|---|---|---|---|---|",
        ]
        raw = summarise(run)
        for name, (agree, corrected) in calibration.items():
            lines.append(
                f"| {name} | {agree.n} | {agree.tpr:.2f} | {agree.tnr:.2f} | {agree.kappa:.2f} "
                f"| {raw[name].mean:.1%} | {corrected.fmt()} |"
            )
        lines.append("")

    tags = sorted({t for r in run.results for t in r.case.tags})
    if tags:
        lines += ["## By tag (all checks pass)", "", "| Tag | n | Pass rate |", "|---|---|---|"]
        by_tag: dict[str, list[float]] = defaultdict(list)
        for r, ok in zip(run.results, _all_pass(run)):
            for t in r.case.tags:
                by_tag[t].append(ok)
        for t in tags:
            lines.append(f"| {t} | {len(by_tag[t])} | {np.mean(by_tag[t]):.0%} |")
        lines.append("")

    lat = np.array([r.output.latency_s for r in run.results])
    costs = [r.output.cost_usd for r in run.results if r.output.cost_usd is not None]
    errors = sum(1 for r in run.results if r.output.error)
    lines += [
        "## Operations",
        "",
        f"- Latency p50 {np.percentile(lat, 50):.2f}s, p95 {np.percentile(lat, 95):.2f}s",
        f"- Agent errors: {errors}",
    ]
    if costs:
        lines.append(f"- Cost: ${sum(costs):.4f} total, ${np.mean(costs):.4f} per case")
    lines.append("")

    failures = [r for r in run.results if not all(s.passed for s in r.scores)]
    if failures:
        lines += [f"## Failures ({len(failures)}, showing {min(len(failures), max_failures)})", ""]
        for r in failures[:max_failures]:
            lines.append(f"**{r.case.id}** · {r.case.input[:120]}")
            lines.append(f"> {r.output.text[:300] or '(no output)'}".replace("\n", " "))
            for s in r.scores:
                if not s.passed:
                    lines.append(f"- `{s.scorer}`: {s.reason[:300]}")
            lines.append("")
    return "\n".join(lines)


def render_comparison(name_a: str, name_b: str, by_scorer: dict[str, PairedComparison]) -> str:
    lines = [
        f"# {name_b} vs {name_a}",
        "",
        "| Scorer | n | A | B | B − A (95% CI) | A-only / B-only | McNemar p |",
        "|---|---|---|---|---|---|---|",
    ]
    for scorer, c in by_scorer.items():
        lines.append(
            f"| {scorer} | {c.n} | {c.pass_rate_a:.1%} | {c.pass_rate_b:.1%} | "
            f"{c.diff.mean:+.1%} [{c.diff.low:+.1%}, {c.diff.high:+.1%}] | {c.a_only} / {c.b_only} | {c.p_value:.3f} |"
        )
    return "\n".join(lines) + "\n"
