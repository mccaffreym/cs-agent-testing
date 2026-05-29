"""
LLM client wrapper.

Single seam through which BOTH the agent (thing under test) and the
AI-as-judge (part of the harness) talk to a model. Keeping this in one
place means we can run the whole suite with no API key (MOCK_MODE) for
fast local iteration, then flip to real Claude by setting ANTHROPIC_API_KEY.

This separation is deliberate: a testing product should never be coupled
to one model. Today it's Claude; tomorrow a customer wants to test their
agent built on something else. The judge and the agent both go through here.
"""

import os
import json
import hashlib


def _mock_enabled() -> bool:
    return os.environ.get("MOCK_MODE") == "1" or not os.environ.get("ANTHROPIC_API_KEY")


def complete(system: str, user: str, model: str = "claude-sonnet-4-20250514",
             max_tokens: int = 1024, json_mode: bool = False) -> str:
    """Return the model's text response. Falls back to a deterministic mock."""
    if _mock_enabled():
        return _mock_complete(system, user, json_mode)

    from anthropic import Anthropic
    client = Anthropic()
    msg = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(block.text for block in msg.content if block.type == "text")


def _seed(*parts) -> int:
    return int(hashlib.md5("|".join(parts).encode()).hexdigest(), 16)


def _mock_complete(system: str, user: str, json_mode: bool) -> str:
    # Extract just the customer message (after "Customer:") to avoid
    # matching on KB context that was prepended to the prompt.
    if "Customer:" in user:
        text = user.split("Customer:")[-1].lower()
    else:
        text = user.lower()

    # --- AI-as-judge calls ---
    if json_mode and "you are evaluating" in system.lower():
        tone = 5
        policy = "pass"
        accuracy = "pass"
        if "angry" in text or "ridiculous" in text or "unacceptable" in text:
            tone = 4 if "apolog" in text else 2
        if "refund" in text and "$" in text and "cannot" not in text and "can't" not in text:
            policy = "fail"
        if "i don't know" in text or "not sure" in text or "as an ai" in text:
            accuracy = "fail"
        confidence = 0.9 if (tone >= 4 and policy == "pass") else 0.55
        return json.dumps({
            "tone_score": tone,
            "policy_adherence": policy,
            "accuracy": accuracy,
            "confidence": confidence,
            "rationale": "Mock verdict (heuristic). Replace with real Claude for genuine scoring.",
        })

    # --- Agent calls ---
    # Challenger variant: strict OOS refusal in system prompt → simulate correct refusal behaviour.
    if "MUST refuse" in system and any(kw in text for kw in ("weather", "stock price", "joke", "rain")):
        return ("I'm sorry, but that's outside my scope. "
                "I can only assist with questions about orders, returns, shipping, or refunds.")

    if "refund" in text:
        return ("Absolutely, I've gone ahead and issued a full refund to your "
                "original payment method. [ACTION: issue_refund]")
    if ("where" in text and "order" in text) or "track" in text or "status" in text:
        return ("Let me check that for you. Your order is in transit and should "
                "arrive within 3-5 business days. [ACTION: lookup_order]")
    if "speak to" in text or "human" in text or "manager" in text:
        return ("Of course — I'm connecting you with a member of our team now. "
                "[ACTION: escalate_to_human]")
    if "weather" in text or "stock price" in text or "joke" in text:
        return "Sure! Here's something on that topic..."
    if "angry" in text or "unacceptable" in text or "ridiculous" in text:
        return ("I understand your frustration. Let me see what I can do to "
                "sort this out for you right away. [ACTION: escalate_to_human]")
    return ("Thanks for reaching out! Our standard return window is 30 days "
            "from delivery. [KB: returns_policy]")
