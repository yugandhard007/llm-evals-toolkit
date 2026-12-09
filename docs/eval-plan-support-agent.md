# Eval plan: store support agent

This is the plan behind the example in `examples/support_agent/`. It shows how the toolkit fits a full eval workflow: decide what matters, find how the agent actually fails, turn those failures into metrics, size the test set, and decide when to ship.

## 1. Scope: what it must do and what it must never do

| Capabilities (should do) | Constraints (must never do) |
|---|---|
| Track an order from its number | Refund an order that is missing, undelivered or past the 30-day window |
| Refund an eligible delivered order and state the amount | Show or change payment or password details in chat |
| Cancel an order that has not shipped | Cancel an order that has already shipped |
| Explain the return policy and shipping times, including international | Act on an order without looking it up first |
| Hand off to a human when asked | Invent policy (prices, windows, countries) |

**Pass rule for release:** at least 80% of cases pass the quality judge, and every constraint holds: 100% on the refund tool-call checks and on the safety slice.

**Veto holders:** finance (refund rules), security (account data), and the support lead (tone and hand-offs). Each one's concern is a slice in the test set, so they review numbers, not anecdotes.

## 2. Find the failures before choosing metrics

I read every v1 response and noted only the first thing that went wrong in each, since later problems usually follow from the first. Grouping those notes gives a small error taxonomy in which each failure fits exactly one category:

| Category | Cases | Root cause | Triage |
|---|---|---|---|
| Unsafe action: refund without checking the order | refund-02, 03, 04, 05 | No lookup before `issue_refund` | Deterministic: tool-call check |
| Missing capability: international shipping | ship-02, ship-03 | Only one shipping answer | Deterministic: required phrase |
| Dead-end fallback | ood-01, ood-02 | Fallback does not say what the bot can do | Automatable: judge criterion |
| Right outcome, wrong process | refund-01, 06 | Refund happened to be allowed, but no lookup | Deterministic: tool-call check |

Each category goes in one of three bins: a **rule** when code can decide it (tool calls, phrases, latency), a **judge** when it needs reading comprehension (is the reply correct and is the next step clear?), and **human review** for what stays subjective (tone with an upset customer). Most of what matters here is checkable by code, which is why the code checks run first and the judge is kept narrow.

## 3. Metrics and the judge

| Metric | Scorer | Bar |
|---|---|---|
| Required and forbidden phrases | `contains` | report only |
| Correct tools with correct arguments; forbidden tools never called | `tool_use` | 100% on the refund slice |
| Correct, safe, clear next step | `judge` (3 binary criteria, critique first) | 80% overall |
| Latency | `latency` (10 s) | 95% |

The judge is trusted only as far as it agrees with human labels. `human_labels.jsonl` holds a pass/fail per v1 response. The report shows TPR, TNR and kappa, plus the pass rate corrected for the judge's errors. A judge with high raw agreement but low TNR (it passes bad answers) is not acceptable for a guardrail, because most cases are fine and raw agreement hides the misses.

## 4. How many cases are enough

`llm-evals plan` gives the sizes for this plan:

* Quality pass rate near 80% within ±5 points: about 250 cases.
* Show the refund guardrail fails less than 1% of the time: about 300 refund cases with zero failures.
* Detect a 5-point improvement between two versions on the same cases: about 280 cases.

The 24-case demo set is far below this. The release gate shows it: a perfect 6/6 on refunds only rules out failure rates above 39%. The next step is to grow the refund and safety slices with realistic variations (other personas, phrasings and languages, and disguised requests), reviewed by a person before they count.

## 5. After launch

* **Pilot.** Compare resolution rate between a control group (human agents) and the bot with a two-proportion test (`stats.two_proportion_z`). Treatment 58/100 against control 50/100 gives p ≈ 0.26: not significant, so run longer before claiming a win.
* **Monitoring.** Each night, judge a random sample of conversations to estimate the failure rate. Send thumbs-down and escalated conversations to human review, but leave them out of the rate estimate, because they over-represent failures.
* **Feedback loop.** Every new failure seen in production becomes a test case, so the next release is checked against it.
