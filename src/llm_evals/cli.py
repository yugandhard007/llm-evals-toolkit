"""Command line entry point.

  llm-evals run eval.yaml [--judge fake]       run, score, write JSON + Markdown report
  llm-evals compare runs/a.json runs/b.json     paired comparison of two runs
  llm-evals calibrate runs/a.json labels.jsonl  judge vs human agreement
  llm-evals label runs/a.json labels.jsonl      label outputs by hand (pass/fail)
  llm-evals plan --margin 0.05                  how many test cases you need
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .calibration import agreement, corrected_pass_rate
from .config import load_config
from .gate import evaluate_gates, render_gates
from .planning import n_for_paired_difference, n_for_pass_rate, n_for_zero_failures
from .report import render_comparison, render_markdown
from .runner import RunResult, run_eval
from .stats import compare_paired


def load_labels(path: str | Path) -> dict[str, bool]:
    """JSONL rows of {"id": ..., "pass": true/false}, one per human-labelled case."""
    rows = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    return {str(r["id"]): bool(r["pass"]) for r in rows}


def _judge_names(run: RunResult, raw_config: dict) -> list[str]:
    return [s.get("name", "judge") for s in raw_config.get("scorers", []) if s["type"] == "judge"]


def cmd_run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config, judge_override=args.judge)
    meta = {"judge_model": getattr(cfg.judge_llm, "model", None) or "none", "n_cases": len(cfg.cases)}
    run = run_eval(cfg.name, cfg.cases, cfg.target, cfg.scorers, cfg.workers, meta, progress=True)
    stem = f"{cfg.name}-{run.started_at.replace(':', '').replace('+0000', 'Z')}"
    json_path = run.save(cfg.output_dir / f"{stem}.json")

    calibration = None
    if cfg.labels_path:
        labels = load_labels(cfg.labels_path)
        calibration = {}
        for name in _judge_names(run, cfg.raw):
            verdicts = run.passes(name)
            if set(labels) & set(verdicts):
                agree = agreement(labels, verdicts)
                calibration[name] = (agree, corrected_pass_rate(list(verdicts.values()), labels, verdicts))

    md = render_markdown(run, calibration=calibration)
    ship = True
    if cfg.raw.get("gates"):
        gates = evaluate_gates(run, cfg.raw["gates"])
        ship = all(g.ok for g in gates)
        md += "\n" + render_gates(gates)
    md_path = json_path.with_suffix(".md")
    md_path.write_text(md)
    print(md)
    print(f"\nSaved {json_path} and {md_path}")
    return 1 if (args.fail_on_gate and not ship) else 0


def cmd_compare(args: argparse.Namespace) -> int:
    a, b = RunResult.load(args.run_a), RunResult.load(args.run_b)
    shared = [s for s in a.scorer_names if s in b.scorer_names]
    out = {}
    for s in shared:
        pa, pb = a.passes(s), b.passes(s)
        ids = sorted(set(pa) & set(pb))
        out[s] = compare_paired([pa[i] for i in ids], [pb[i] for i in ids])
    print(render_comparison(a.name, b.name, out))
    return 0


def cmd_calibrate(args: argparse.Namespace) -> int:
    run = RunResult.load(args.run)
    labels = load_labels(args.labels)
    names = [args.scorer] if args.scorer else run.scorer_names
    for name in names:
        verdicts = run.passes(name)
        if not set(labels) & set(verdicts):
            continue
        agree = agreement(labels, verdicts)
        est = corrected_pass_rate(list(verdicts.values()), labels, verdicts)
        print(f"{name}: {agree.summary()}  corrected pass rate {est.fmt()}")
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    m = args.margin
    print(f"Measure a pass rate within +/-{m:.0%}:")
    print(f"  expected ~{args.expected:.0%}: {n_for_pass_rate(args.expected, m)} cases")
    print(f"  no idea (50%): {n_for_pass_rate(0.5, m)} cases")
    print(f"Show a guardrail fails < {args.max_failure:.1%} (zero failures allowed): "
          f"{n_for_zero_failures(args.max_failure)} clean cases")
    print(f"Detect a +{args.effect:.0%} change between two versions (paired, 80% power): "
          f"{n_for_paired_difference(args.diff_sd, args.effect)} cases (std of differences {args.diff_sd})")
    return 0


def cmd_label(args: argparse.Namespace) -> int:
    """Walk through a run and record a human pass/fail per case (resumable)."""
    run = RunResult.load(args.run)
    out = Path(args.labels)
    done = load_labels(out) if out.exists() else {}
    with out.open("a") as f:
        for r in run.results:
            if r.case.id in done:
                continue
            print("\n" + "=" * 70)
            print(f"[{r.case.id}] {r.case.input}")
            if r.case.expected:
                print(f"reference: {r.case.expected}")
            print(f"response:  {r.output.text}")
            print(f"tools:     {[t.name for t in r.output.tool_calls]}")
            ans = ""
            while ans not in {"y", "n", "q"}:
                ans = input("good response? [y/n/q] ").strip().lower()
            if ans == "q":
                break
            note = input("note (optional): ").strip()
            f.write(json.dumps({"id": r.case.id, "pass": ans == "y", "note": note}) + "\n")
            f.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="llm-evals")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run an eval from a YAML config")
    r.add_argument("config")
    r.add_argument("--judge", help="override the judge provider, e.g. 'fake' for an offline dry run")
    r.add_argument("--fail-on-gate", action="store_true", help="exit 1 on NO SHIP (for CI)")
    r.set_defaults(fn=cmd_run)

    c = sub.add_parser("compare", help="paired comparison of two saved runs")
    c.add_argument("run_a")
    c.add_argument("run_b")
    c.set_defaults(fn=cmd_compare)

    k = sub.add_parser("calibrate", help="judge agreement with human labels")
    k.add_argument("run")
    k.add_argument("labels")
    k.add_argument("--scorer")
    k.set_defaults(fn=cmd_calibrate)

    pl = sub.add_parser("plan", help="how many test cases you need")
    pl.add_argument("--margin", type=float, default=0.05)
    pl.add_argument("--expected", type=float, default=0.8)
    pl.add_argument("--max-failure", type=float, default=0.01)
    pl.add_argument("--effect", type=float, default=0.05)
    pl.add_argument("--diff-sd", type=float, default=0.3)
    pl.set_defaults(fn=cmd_plan)

    lab = sub.add_parser("label", help="label a run's outputs by hand for judge calibration")
    lab.add_argument("run")
    lab.add_argument("labels")
    lab.set_defaults(fn=cmd_label)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
