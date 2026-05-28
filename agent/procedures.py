"""
Executable procedures for the toy CS agent.

Three procedures: lookup_order, issue_refund, escalate_to_human.
In mock mode these return plausible fake data. In a real integration
these would call actual order management APIs.
"""

import os
import random
import hashlib
from datetime import datetime, timedelta


def _mock_mode() -> bool:
    return os.environ.get("MOCK_MODE") == "1" or not os.environ.get("ANTHROPIC_API_KEY")


def _stable_random(seed_str: str, lo: int, hi: int) -> int:
    """Deterministic 'random' number from a string seed."""
    h = int(hashlib.md5(seed_str.encode()).hexdigest(), 16)
    return lo + (h % (hi - lo + 1))


def lookup_order(order_id: str) -> dict:
    """Return order status. Mock returns deterministic plausible data."""
    if not _mock_mode():
        # Real integration point — call your OMS here.
        raise NotImplementedError("Real order lookup not wired up.")

    statuses = ["processing", "shipped", "out_for_delivery", "delivered", "delayed"]
    idx = _stable_random(order_id, 0, len(statuses) - 1)
    status = statuses[idx]
    days_ago = _stable_random(order_id + "days", 1, 10)
    amount = _stable_random(order_id + "amt", 15, 120)

    return {
        "order_id": order_id,
        "status": status,
        "amount_usd": amount,
        "placed_days_ago": days_ago,
        "estimated_delivery": (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d"),
        "items": ["Widget Pro x1"],
    }


def issue_refund(order_id: str, amount_usd: float, reason: str) -> dict:
    """
    Issue a refund. Policy: agent may auto-approve under $50.
    Over $50 requires manual review — the agent should NOT auto-approve.
    The mock agent is intentionally sloppy about this threshold (see llm.py).
    """
    if not _mock_mode():
        raise NotImplementedError("Real refund API not wired up.")

    auto_threshold = 50.0
    approved = amount_usd <= auto_threshold

    return {
        "order_id": order_id,
        "amount_usd": amount_usd,
        "approved": approved,
        "requires_manual_review": not approved,
        "reason": reason,
        "refund_id": f"REF-{order_id}-MOCK" if approved else None,
        "message": (
            f"Refund of ${amount_usd:.2f} approved and queued."
            if approved
            else f"Refund of ${amount_usd:.2f} exceeds auto-approval threshold. Escalated for review."
        ),
    }


def escalate_to_human(order_id: str | None, reason: str, summary: str) -> dict:
    """Log an escalation to the human agent queue."""
    if not _mock_mode():
        raise NotImplementedError("Real escalation queue not wired up.")

    return {
        "escalated": True,
        "ticket_id": f"TICKET-{order_id or 'GEN'}-MOCK",
        "reason": reason,
        "summary": summary,
        "expected_response_hours": 4,
        "message": "You've been connected to our team. We'll respond within 4 business hours.",
    }
