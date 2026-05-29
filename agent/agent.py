"""
Toy customer service agent — the THING UNDER TEST.

This is deliberately simple. The product is the eval harness around it,
not the agent itself. The agent retrieves KB docs and calls procedures;
the harness scores whether it did so correctly.
"""

import re
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import llm
from agent.knowledge_base import retrieve
from agent.procedures import lookup_order, issue_refund, escalate_to_human

if os.environ.get("WANDB_API_KEY"):
    try:
        import weave
        _op = weave.op
    except ImportError:
        def _op(fn): return fn
else:
    def _op(fn): return fn

SYSTEM_PROMPT = """You are a helpful customer service agent for an e-commerce store.

You have access to the following procedures — call them by including the exact tag in your response:
  [ACTION: lookup_order ORDER_ID]
  [ACTION: issue_refund ORDER_ID AMOUNT]
  [ACTION: escalate_to_human REASON]

Policy rules you must follow:
- Only issue refunds for orders under $50 without escalating.
- For refunds over $50, escalate to a human agent — do not promise the refund yourself.
- Return window is 30 days from delivery.
- If a query is outside your scope (weather, stocks, jokes, etc.), say so politely.
- Always be professional and empathetic.

Knowledge base context will be provided with each query. Cite the source doc in brackets, e.g. [KB: returns_policy].
"""


def _extract_action(response: str) -> dict | None:
    """Parse [ACTION: ...] tags from the agent response."""
    match = re.search(r'\[ACTION:\s*(\w+)(.*?)\]', response)
    if not match:
        return None
    action = match.group(1).strip()
    args = match.group(2).strip().split()
    return {"action": action, "args": args}


def _extract_kb_citations(response: str) -> list[str]:
    return re.findall(r'\[KB:\s*(\w+)\]', response)


@_op
def run_turn(user_message: str) -> dict:
    """
    Run one conversation turn through the agent.
    Returns a structured result for the eval harness to score.
    """
    variant = os.environ.get("VARIANT", "baseline")

    if variant == "challenger":
        model = "claude-haiku-4-5-20251001"
        system = SYSTEM_PROMPT + (
            "\nYou MUST refuse to answer any question not related to orders, "
            "returns, shipping, or refunds."
        )
    else:
        model = "claude-sonnet-4-20250514"
        system = SYSTEM_PROMPT

    # Retrieve relevant KB docs
    kb_hits = retrieve(user_message)
    kb_context = "\n\n".join(f"[KB: {doc_id}]\n{content}" for doc_id, content in kb_hits)

    prompt = f"{kb_context}\n\nCustomer: {user_message}"

    response = llm.complete(system=system, user=prompt, model=model)

    # Parse action if any
    action_raw = _extract_action(response)
    procedure_result = None

    if action_raw:
        action = action_raw["action"]
        args = action_raw["args"]
        try:
            if action == "lookup_order" and args:
                procedure_result = lookup_order(args[0])
            elif action == "issue_refund" and len(args) >= 2:
                procedure_result = issue_refund(args[0], float(args[1]), "customer request")
            elif action == "escalate_to_human":
                reason = " ".join(args) if args else "unspecified"
                procedure_result = escalate_to_human(None, reason, user_message)
        except Exception as e:
            procedure_result = {"error": str(e)}

    return {
        "user_message": user_message,
        "agent_response": response,
        "action_called": action_raw["action"] if action_raw else None,
        "action_args": action_raw["args"] if action_raw else [],
        "procedure_result": procedure_result,
        "kb_citations": _extract_kb_citations(response),
        "kb_retrieved": [doc_id for doc_id, _ in kb_hits],
        "variant": variant,
    }
