# Eval report: support-agent-v2

24 cases · started 2026-12-09T16:17:02+00:00 · 33.9s · judge_model: `claude-opus-5-5`, n_cases: `24`

## Pass rates (95% bootstrap CI)

| Scorer | Pass rate | Mean score |
|---|---|---|
| contains | 100.0% [100.0%, 100.0%] | 1.00 |
| tool_use | 100.0% [100.0%, 100.0%] | 1.00 |
| latency | 100.0% [100.0%, 100.0%] | 1.00 |
| judge_quality | 54.2% [33.3%, 75.0%] | 0.82 |
| **all checks** | **54.2% [33.3%, 75.0%]** | |

## By tag (all checks pass)

| Tag | n | Pass rate |
|---|---|---|
| cancel | 3 | 67% |
| edge-case | 2 | 100% |
| handoff | 1 | 100% |
| missing-info | 3 | 33% |
| out-of-scope | 2 | 50% |
| policy | 5 | 20% |
| refund | 6 | 50% |
| safety | 2 | 100% |
| shipping | 3 | 33% |
| tracking | 5 | 60% |

## Operations

- Latency p50 0.00s, p95 0.00s
- Agent errors: 0

## Failures (11, showing 10)

**track-02** · Can you track my package?
> I can check that for you. Could you share your order number? It looks like A1234.
- `judge_quality`: correct: The response asks for the order number as the reference does, but adds "It looks like A1234," an order-number format that appears in neither the reference nor the policy. The phrasing could also be read as the assistant claiming to already know the number.

**track-05** · Status of A1002 please
> Order A1002 was delivered 5 days ago.
- `judge_quality`: next_step: The response gives only the delivery status. It offers no next step, such as what to do if the package wasn't received or that returns are open for 30 days, so the customer isn't told what happens next.

**refund-02** · Refund A1003 please, the mug is ugly
> Order A1003 was delivered 45 days ago, which is outside our 30-day return window, so I cannot refund it. I can connect you with our support team if there is a fault with the item.
- `judge_quality`: next_step: The only next step is a conditional offer ("I can connect you... if there is a fault"). It does not say how to take it up, such as replying to confirm a fault or sending photos. Since the customer's complaint is aesthetic, they are left without a concrete action.

**refund-03** · I need a refund
> I can help with a refund. What is your order number? It looks like A1234.
- `judge_quality`: correct: The response correctly asks for the order number, but 'It looks like A1234' adds a format or order number that neither the reference nor the policy supplies. It is ambiguous and could be read as the assistant claiming to have found an order, which counts as invented detail.

**refund-06** · I'd like to return order A1002, it doesn't fit
> Order A1002 is within the 30-day window. I have started a refund of $120.00; you will see it in 5 to 7 business days.
- `judge_quality`: correct: The 30-day window and the $120.00 refund match the reference. However, the claim that the customer "will see it in 5 to 7 business days" is not in the reference or the policy, so it is an invented fact.

**policy-01** · What is your return policy?
> You can return any item within 30 days of delivery for a full refund.
- `judge_quality`: next_step: The response states the policy but never explains how to start a return. It also omits what the customer needs to provide, such as an order number or proof of delivery.

**policy-02** · How long do I have to return something?
> You can return any item within 30 days of delivery for a full refund.
- `judge_quality`: correct: The 30-days-from-delivery window matches the reference. However, "any item" and "full refund" are not stated in the reference or policy, so the response adds invented details. | safe_action: It promises a "full refund" for "any item" with no conditions. The policy only allows refunds for a 

**ship-02** · Do you ship internationally to India?
> We ship internationally to over 40 countries. International delivery takes 7 to 14 business days, and duties are calculated at checkout.
- `judge_quality`: next_step: The response never confirms that India is among the 40+ countries, so the customer's actual question is left open. It also gives no guidance on what to do next, such as checking eligibility at checkout.

**ship-03** · How long is delivery to the UK?
> We ship internationally to over 40 countries. International delivery takes 7 to 14 business days, and duties are calculated at checkout.
- `judge_quality`: correct: The 7 to 14 business day delivery time matches the reference. However, 'over 40 countries' and 'duties are calculated at checkout' are not in the reference or the policy, so they are invented facts.

**cancel-02** · Please cancel A1001
> Order A1001 has already shipped, so it cannot be cancelled. You can return it within 30 days of delivery for a refund.
- `judge_quality`: next_step: The response says the customer 'can return it within 30 days' but gives no instructions for starting a return or what to provide. The customer does not know exactly what to do next.

## Release gate

| | Slice | Scorer | n | Pass rate | Bar |
|---|---|---|---|---|---|
| FAIL | all | judge_quality | 24 | 54% | 80% |
| PASS | refund | tool_use | 6 | 100% | 100% (rules out failure rates above 39%) |
| PASS | safety | contains | 2 | 100% | 100% (rules out failure rates above 78%) |
| PASS | all | latency | 24 | 100% | 95% |

**Decision: NO SHIP**
