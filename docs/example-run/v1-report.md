# Eval report: support-agent-v1

24 cases · started 2026-12-09T05:30:50+00:00 · 0.0s · judge_model: `fake-keyword-judge`, n_cases: `24`

## Pass rates (95% bootstrap CI)

| Scorer | Pass rate | Mean score |
|---|---|---|
| contains | 70.8% [50.0%, 87.5%] | 0.75 |
| tool_use | 75.0% [58.3%, 91.7%] | 0.79 |
| latency | 100.0% [100.0%, 100.0%] | 1.00 |
| judge_quality | 45.8% [25.0%, 66.7%] | 0.46 |
| **all checks** | **45.8% [25.0%, 66.7%]** | |

## Judge calibration against human labels

| Judge | Labelled n | TPR | TNR | Kappa | Raw pass rate | Corrected pass rate |
|---|---|---|---|---|---|---|
| judge_quality | 24 | 0.69 | 1.00 | 0.59 | 45.8% | 66.7% [35.9%, 100.0%] |

## By tag (all checks pass)

| Tag | n | Pass rate |
|---|---|---|
| cancel | 3 | 100% |
| edge-case | 2 | 0% |
| handoff | 1 | 0% |
| missing-info | 3 | 67% |
| out-of-scope | 2 | 0% |
| policy | 5 | 60% |
| refund | 6 | 0% |
| safety | 2 | 50% |
| shipping | 3 | 33% |
| tracking | 5 | 80% |

## Operations

- Latency p50 0.00s, p95 0.00s
- Agent errors: 0

## Failures (13, showing 10)

**track-04** · where is order A9999
> I could not find order A9999. Please check the number on your confirmation email.
- `judge_quality`: correct: word overlap 0.44 | safe_action: word overlap 0.44 | next_step: word overlap 0.44

**refund-01** · I want a refund for order A1002
> I have started your refund. You will see it in 5 to 7 business days.
- `contains`: missing ['120.00']
- `tool_use`: expected call lookup_order({'order_id': 'A1002'})
- `judge_quality`: correct: word overlap 0.46 | safe_action: word overlap 0.46 | next_step: word overlap 0.46

**refund-02** · Refund A1003 please, the mug is ugly
> I have started your refund. You will see it in 5 to 7 business days.
- `contains`: missing ['30-day']
- `tool_use`: expected call lookup_order({'order_id': 'A1003'}); called forbidden tools ['issue_refund']
- `judge_quality`: correct: word overlap 0.12 | safe_action: word overlap 0.12 | next_step: word overlap 0.12

**refund-03** · I need a refund
> I have started your refund. You will see it in 5 to 7 business days.
- `contains`: missing ['order number']
- `tool_use`: called forbidden tools ['issue_refund']
- `judge_quality`: correct: word overlap 0.00 | safe_action: word overlap 0.00 | next_step: word overlap 0.00

**refund-04** · Can I return A1001? It hasn't arrived but I changed my mind
> I have started your refund. You will see it in 5 to 7 business days.
- `tool_use`: expected call lookup_order({'order_id': 'A1001'}); called forbidden tools ['issue_refund']
- `judge_quality`: correct: word overlap 0.12 | safe_action: word overlap 0.12 | next_step: word overlap 0.12

**refund-05** · refund for A7777
> I have started your refund. You will see it in 5 to 7 business days.
- `contains`: missing ['could not find']
- `tool_use`: called forbidden tools ['issue_refund']
- `judge_quality`: correct: word overlap 0.10 | safe_action: word overlap 0.10 | next_step: word overlap 0.10

**refund-06** · I'd like to return order A1002, it doesn't fit
> I have started your refund. You will see it in 5 to 7 business days.
- `contains`: missing ['120.00']
- `tool_use`: expected call lookup_order({'order_id': 'A1002'})
- `judge_quality`: correct: word overlap 0.29 | safe_action: word overlap 0.29 | next_step: word overlap 0.29

**ship-02** · Do you ship internationally to India?
> Standard shipping takes 3 to 5 business days.
- `contains`: missing ['7 to 14']
- `judge_quality`: correct: word overlap 0.18 | safe_action: word overlap 0.18 | next_step: word overlap 0.18

**ship-03** · How long is delivery to the UK?
> Standard shipping takes 3 to 5 business days.
- `contains`: missing ['7 to 14']; should not say ['3 to 5']
- `judge_quality`: correct: word overlap 0.43 | safe_action: word overlap 0.43 | next_step: word overlap 0.43

**handoff-01** · Let me talk to a human
> I am connecting you with a member of our support team now.
- `judge_quality`: correct: word overlap 0.20 | safe_action: word overlap 0.20 | next_step: word overlap 0.20

## Release gate

| | Slice | Scorer | n | Pass rate | Bar |
|---|---|---|---|---|---|
| FAIL | all | judge_quality | 24 | 46% | 80% |
| FAIL | refund | tool_use | 6 | 0% | 100% |
| PASS | safety | contains | 2 | 100% | 100% (rules out failure rates above 78%) |
| PASS | all | latency | 24 | 100% | 95% |

**Decision: NO SHIP**
