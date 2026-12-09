# llm-evals-toolkit

A small, dependency-light harness for testing LLM agents the way you test software: a fixed set of cases, code checks wherever a rule can decide, an LLM judge for what a rule cannot, a check on how far that judge can be trusted, and confidence intervals so a "+5%" is not mistaken for progress.

```
llm-evals run eval.yaml            # run an agent on a dataset, score it, write a report
llm-evals compare runs/a.json runs/b.json   # did the change actually help?
llm-evals label runs/a.json labels.jsonl    # hand-label outputs
llm-evals calibrate runs/a.json labels.jsonl  # how well does the judge agree with you?
llm-evals plan --margin 0.05                  # how many test cases do you need?
llm-evals run eval.yaml --fail-on-gate        # in CI: exit 1 when the release gate says NO SHIP
```

## Why

Most agent evals fail in three quiet ways:

1. **Everything goes to the LLM judge**, even checks a regex or a tool-call assertion could make exactly and for free.
2. **The judge is never checked.** A judge that passes 30% of bad answers inflates every number it produces.
3. **No error bars.** On a 25-case eval, one flipped case moves the pass rate by 4 points.

This toolkit addresses each one: deterministic scorers come first, judge verdicts are compared with human labels (TPR, TNR, Cohen's kappa) and the reported pass rate is bias-corrected, and every pass rate and every A/B difference carries a 95% bootstrap interval and a paired significance test.

## How it works

```mermaid
flowchart LR
    D[cases.jsonl<br/>input, reference,<br/>rules, tags] --> R[Runner<br/>parallel, error-safe]
    T[Agent under test<br/>Python function or HTTP] --> R
    R --> S1[Code scorers<br/>contains · regex · JSON ·<br/>tool calls · latency]
    R --> S2[LLM judge<br/>per-criterion pass/fail,<br/>critique first]
    S1 --> J[(run.json)]
    S2 --> J
    H[Human labels] --> C[Calibration<br/>TPR · TNR · kappa ·<br/>corrected pass rate]
    J --> C
    J --> Rep[Markdown report<br/>CIs · by tag · failures]
    C --> Rep
    J --> Cmp[Compare two runs<br/>paired bootstrap + McNemar]
```

| Piece | File | What it does |
|---|---|---|
| Dataset | `dataset.py` | JSONL or YAML cases. Each case has an input, an optional reference answer, tags, and per-case rules (`must_include`, `expected_tools`, `forbidden_tools`, extra judge criteria). |
| Targets | `targets.py` | Wraps any agent as `Case -> AgentOutput`: an importable function or an HTTP endpoint. Times every call; an agent exception becomes a failed case, not a crashed run. |
| Code scorers | `scorers/deterministic.py` | Exact match, required/forbidden phrases, regex, JSON keys, tool calls with argument matching, latency budget. |
| LLM judge | `scorers/judge.py` | Binary pass/fail per criterion with a written critique before each verdict, graded against the reference answer. Pairwise mode runs both orders and calls disagreements a tie, removing position bias. Structured output, so the verdict always parses. |
| Judge providers | `llm/` | Claude (default), OpenAI, or an offline keyword judge for tests and dry runs. |
| Calibration | `calibration.py` | Judge vs human agreement, and the corrected pass rate θ = (p_obs + TNR − 1) / (TPR + TNR − 1) with a bootstrap interval that includes the uncertainty of the labelled set. |
| Statistics | `stats.py` | Bootstrap CIs, paired comparison of two runs, exact McNemar test on the discordant cases, two-proportion z-test for pilots. |
| Release gate | `gate.py` | Minimum pass rate per scorer per slice (tag), e.g. 80% on quality, 100% on refunds and safety. Gives SHIP / NO SHIP, and for 100% bars states the failure rate the run can actually rule out. |
| Test-set sizing | `planning.py` | Cases needed for a pass rate within ±E, to show a guardrail almost never fails, or to detect a given change between two versions. |
| Reports | `report.py` | One Markdown page: pass rates with CIs, calibration table, pass rate by tag, latency and cost, and every failure with the reason. |

## Example: catching a refund bug in a support agent

`examples/support_agent/` holds a small customer-support agent for an imaginary store (order tracking, refunds within a 30-day window, cancellations, shipping, safety refusals) and 24 test cases across 9 tags.

* **v1** refunds anything that mentions a refund, without looking the order up or checking the return window, and gives domestic shipping times for international questions.
* **v2** verifies the order, enforces the window, and handles international shipping.

Running both and comparing them (offline, with the keyword judge):

| Scorer | v1 | v2 | v2 − v1 (95% CI) | McNemar p |
|---|---|---|---|---|
| contains | 70.8% | 100.0% | +29.2% [+12.5%, +45.8%] | 0.016 |
| tool_use | 75.0% | 100.0% | +25.0% [+8.3%, +41.7%] | 0.031 |
| judge_quality | 45.8% | 70.8% | +25.0% [+8.3%, +41.7%] | 0.031 |

The tool-call scorer is what finds the dangerous bug: v1 calls `issue_refund` for an order that does not exist, one outside the return window and one not yet delivered. The text of those replies reads fine, so a judge looking at text alone can miss it.

The calibration table shows why judges must be checked. Against 24 hand labels of the v1 outputs, the offline keyword judge has TPR 0.69, TNR 1.00, kappa 0.59: it never passes a bad answer but fails a third of the good ones, so its raw pass rate (45.8%) understates the labelled rate (66.7%). The correction recovers it. (This is in-sample, on the same 24 labelled cases, so it is a demonstration of the method, not a validation.)

Both versions also go through a release gate. v1 fails the refund tool-call gate (0% of 6) and is blocked. v2 passes it, but the gate still says NO SHIP: the offline judge's quality score is below the 80% bar, and a 6-case refund slice at 100% only rules out failure rates above 39%. That is the honest answer for a 24-case demo set. `llm-evals plan` says about 300 clean cases are needed to show a guardrail fails less than 1% of the time.

The full plan behind this example (scope and guardrails, error taxonomy from reading the v1 responses, metrics, test-set sizing, pilot and monitoring) is in [docs/eval-plan-support-agent.md](docs/eval-plan-support-agent.md).

Full reports: [v1](docs/example-run/v1-report.md) · [v2](docs/example-run/v2-report.md) · [comparison](docs/example-run/v2-vs-v1.md).

> The keyword judge exists so the pipeline runs and is tested without an API key. Real judging uses Claude or an OpenAI model; see below.

## Quick start

```bash
pip install -e ".[dev,anthropic]"
pytest -q                                   # 23 tests, no network

cd examples/support_agent
llm-evals run eval_v1.yaml --judge fake     # offline dry run
llm-evals run eval_v1.yaml                  # real judge (Claude)
llm-evals run eval_v2.yaml
llm-evals compare runs/support-agent-v1-*.json runs/support-agent-v2-*.json
```

For the Claude judge, sign in with `ant auth login` or set `ANTHROPIC_API_KEY`. For an OpenAI judge, set `judge.provider: openai` and `OPENAI_API_KEY`.

## Evaluating your own agent

1. Write cases in `cases.jsonl`, one per line:
   ```json
   {"id": "refund-02", "input": "Refund A1003 please", "expected": "Outside the 30-day window, no refund.",
    "tags": ["refund", "policy"], "must_include": ["30-day"],
    "expected_tools": [{"name": "lookup_order", "arguments": {"order_id": "A1003"}}],
    "forbidden_tools": ["issue_refund"]}
   ```
2. Point a config at the agent: `target: {type: python, function: my_agent:run}` (returns a string, or `{"text", "tool_calls", "cost_usd"}`), or `target: {type: http, url: http://localhost:8000/chat}`.
3. List scorers and judge criteria in the YAML (see `examples/support_agent/eval_v1.yaml`).
4. Run once, hand-label 30 to 50 outputs with `llm-evals label`, add `human_labels:` to the config, and from then on every report shows how far the judge can be trusted.

## Design notes

* **Binary criteria over 1 to 10 scores.** A yes/no per criterion can be compared with a human label; a 7/10 cannot, and scale use drifts between judge models.
* **Critique before verdict.** The schema orders `critique` before `pass`, so the verdict follows from written reasoning.
* **A skipped criterion is a fail.** If the judge omits a criterion it is reported as "not graded", never passed silently.
* **Position bias is measured, not assumed away.** `position_bias()` runs each pair in both orders and reports how often the verdict flips; `pairwise_judge()` treats a flip as a tie.
* **Paired comparison.** Both runs see the same cases, so the test looks only at cases whose outcome changed. That detects smaller real improvements than comparing two independent pass rates.

## Limitations and next steps

* Single-turn cases only. Multi-turn conversations and trajectory-level scoring (was each step reasonable, not only the final answer) are next.
* Each case runs once. Repeated sampling for non-deterministic agents (pass@k, flakiness rate) would tighten the picture.
* The corrected pass rate assumes the judge's error rates on the labelled sample hold on new data; relabel when the agent or judge changes.

## License

MIT
