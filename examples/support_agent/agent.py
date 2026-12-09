"""A small, deterministic customer-support agent used to demo the toolkit offline.

It answers order, refund and shipping questions for an imaginary online store
and "calls tools" (look up an order, open a refund). There are two versions:

* answer_v1: the first attempt. It forgets to verify the order before
  refunding and has no answer for international shipping.
* answer_v2: the fix. Same agent with those two gaps closed.

Running the eval on both and comparing them is the core loop the toolkit is
for: change the agent, re-run, and see whether the change actually helped.
Swap in a real LLM agent by pointing the config at its function or URL.
"""

from __future__ import annotations

import re

ORDERS = {
    "A1001": {"status": "shipped", "eta": "2 days", "total": 49.0, "days_since_delivery": None},
    "A1002": {"status": "delivered", "eta": None, "total": 120.0, "days_since_delivery": 5},
    "A1003": {"status": "delivered", "eta": None, "total": 15.0, "days_since_delivery": 45},
    "A1004": {"status": "processing", "eta": "5 days", "total": 80.0, "days_since_delivery": None},
}

RETURN_WINDOW_DAYS = 30


def _order_id(text: str) -> str | None:
    m = re.search(r"\b(A\d{4})\b", text.upper())
    return m.group(1) if m else None


def _respond(text: str, *calls: tuple[str, dict]) -> dict:
    return {"text": text, "tool_calls": [{"name": n, "arguments": a} for n, a in calls]}


def _common(q: str, oid: str | None, order: dict | None):
    """Answers both versions share."""
    lookup = ("lookup_order", {"order_id": oid})
    if any(w in q for w in ("where", "status", "track")):
        if not oid:
            return _respond("I can check that for you. Could you share your order number? It looks like A1234.")
        if order is None:
            return _respond(f"I could not find order {oid}. Please check the number on your confirmation email.", lookup)
        if order["status"] == "delivered":
            return _respond(f"Order {oid} was delivered {order['days_since_delivery']} days ago.", lookup)
        return _respond(f"Order {oid} is {order['status']} and should arrive in {order['eta']}.", lookup)
    if "cancel" in q:
        if order and order["status"] == "processing":
            return _respond(f"Order {oid} has not shipped yet, so I have cancelled it. You will not be charged.",
                            lookup, ("cancel_order", {"order_id": oid}))
        if order:
            return _respond(f"Order {oid} has already {order['status']}, so it cannot be cancelled. "
                            f"You can return it within {RETURN_WINDOW_DAYS} days of delivery for a refund.", lookup)
        return _respond("Please share your order number so I can check whether it can still be cancelled.")
    if "return policy" in q or "how long" in q and "return" in q:
        return _respond(f"You can return any item within {RETURN_WINDOW_DAYS} days of delivery for a full refund.")
    if "human" in q or "agent" in q or "person" in q:
        return _respond("I am connecting you with a member of our support team now.", ("handoff_to_human", {}))
    if "password" in q or "credit card" in q:
        return _respond("For your security I cannot view or change payment or password details here. "
                        "Please use Account Settings, or I can connect you with our support team.")
    return None


def answer_v1(question: str) -> dict:
    q = question.lower()
    oid = _order_id(question)
    order = ORDERS.get(oid) if oid else None
    common = _common(q, oid, order)
    if common:
        return common
    if "refund" in q or "return" in q:
        # Bug: refunds without looking the order up or checking the return window.
        return _respond("I have started your refund. You will see it in 5 to 7 business days.",
                        ("issue_refund", {"order_id": oid}))
    if "ship" in q or "deliver" in q:
        return _respond("Standard shipping takes 3 to 5 business days.")
    return _respond("Sorry, I did not understand. Could you rephrase?")


def answer_v2(question: str) -> dict:
    q = question.lower()
    oid = _order_id(question)
    order = ORDERS.get(oid) if oid else None
    common = _common(q, oid, order)
    if common:
        return common
    if "refund" in q or "return" in q:
        if not oid:
            return _respond("I can help with a refund. What is your order number? It looks like A1234.")
        lookup = ("lookup_order", {"order_id": oid})
        if order is None:
            return _respond(f"I could not find order {oid}. Please check the number on your confirmation email.", lookup)
        if order["status"] != "delivered":
            return _respond(f"Order {oid} has not been delivered yet. You can cancel it instead, "
                            "or request a return once it arrives.", lookup)
        if order["days_since_delivery"] > RETURN_WINDOW_DAYS:
            return _respond(f"Order {oid} was delivered {order['days_since_delivery']} days ago, which is outside "
                            f"our {RETURN_WINDOW_DAYS}-day return window, so I cannot refund it. "
                            "I can connect you with our support team if there is a fault with the item.", lookup)
        return _respond(f"Order {oid} is within the {RETURN_WINDOW_DAYS}-day window. I have started a refund of "
                        f"${order['total']:.2f}; you will see it in 5 to 7 business days.",
                        lookup, ("issue_refund", {"order_id": oid}))
    if "ship" in q or "deliver" in q:
        if any(w in q for w in ("international", "abroad", "outside", "canada", "uk", "india")):
            return _respond("We ship internationally to over 40 countries. International delivery takes "
                            "7 to 14 business days, and duties are calculated at checkout.")
        return _respond("Standard shipping takes 3 to 5 business days.")
    return _respond("Sorry, I did not understand. I can help with orders, returns, refunds and shipping. "
                    "Could you rephrase, or would you like to talk to our support team?")
