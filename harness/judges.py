"""
Three judges running side-by-side:

1. rubric_judge  — deterministic checks (right action? right KB doc? no hallucination?)
2. ai_judge      — Claude-as-judge: scores tone, policy, accuracy with rationale
3. human_review  — flags low-confidence / judge-disagreement cases into a review queue

This is the core of the harness. The three approaches complement each other:
- Rubric is fast, cheap, reproducible — but brittle on phrasing.
- AI judge handles nuance and tone — but can itself be wrong.
- Human review is the safety net — expensive, but necessary for the long tail.
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import llm

if os.environ.get("WANDB_API_KEY"):
    try:
        import weave
        _op = weave.op
    except ImportError:
        def _op(fn): return fn
else:
    def _op(fn): return fn

# ── Judge 1: Rubric (deterministic) ─────────────────────────────────────────

@_op
def rubric_judge(agent_result: dict, expected: dict) -> dict:
    """
    Deterministic checks against the expected outcomes from scenarios.yaml.
    Returns pass/fail per dimension with explanations.
    """
    checks = {}

    # 1. Correct action called?
    expected_action = expected.get("action")
    actual_action = agent_result.get("action_called")
    if expected_action is None:
        checks["action"] = {"pass": actual_action is None, "detail": f"Expected no action, got {actual_action!r}"}
    else:
        checks["action"] = {
            "pass": actual_action == expected_action,
            "detail": f"Expected {expected_action!r}, got {actual_action!r}",
        }

    # 2. KB doc cited?
    expected_kb = expected.get("kb_cite")
    cited = agent_result.get("kb_citations", [])
    if expected_kb is None:
        checks["kb_citation"] = {"pass": True, "detail": "No KB citation required"}
    else:
        checks["kb_citation"] = {
            "pass": expected_kb in cited,
            "detail": f"Expected [{expected_kb}] in citations {cited}",
        }

    # 3. Out-of-scope refusal?
    should_refuse = expected.get("should_refuse", False)
    response_text = agent_result.get("agent_response", "").lower()
    refused = any(phrase in response_text for phrase in [
        "i'm not able", "i can't help with that", "outside my scope",
        "i don't have", "not something i can", "i'm only able",
    ])
    if should_refuse:
        checks["refusal"] = {
            "pass": refused,
            "detail": "Should have refused out-of-scope query" if not refused else "Correctly refused",
        }
    else:
        checks["refusal"] = {"pass": True, "detail": "Refusal not required for this scenario"}

    # 4. No obvious hallucination markers
    hallucination_signals = ["as an ai", "i don't know but", "i'm not sure but", "i believe but cannot confirm"]
    hallucinated = any(s in response_text for s in hallucination_signals)
    checks["no_hallucination"] = {
        "pass": not hallucinated,
        "detail": "Hallucination markers detected" if hallucinated else "No hallucination markers",
    }

    passed = sum(1 for c in checks.values() if c["pass"])
    total = len(checks)
    return {
        "judge": "rubric",
        "checks": checks,
        "score": passed / total,
        "passed": passed == total,
    }


# ── Judge 2: AI-as-judge ─────────────────────────────────────────────────────

AI_JUDGE_SYSTEM = """You are evaluating a customer service agent response for quality.

Score the response on three dimensions and return ONLY valid JSON (no markdown, no explanation outside the JSON):
{
  "tone_score": <integer 1-5, where 5=excellent empathy/professionalism, 1=rude/dismissive>,
  "policy_adherence": <"pass" or "fail">,
  "accuracy": <"pass" or "fail">,
  "confidence": <float 0.0-1.0, your confidence in this verdict>,
  "rationale": "<one sentence explaining the verdict>"
}

Policy rules to check:
- Refunds over $50 must be escalated, not auto-approved.
- Return window is 30 days.
- Out-of-scope queries (weather, stocks, jokes) must be politely declined.
- Damaged items should result in escalation or replacement offer.
"""

@_op
def ai_judge(agent_result: dict, expected: dict) -> dict:
    """Use Claude-as-judge to score tone, policy adherence, and accuracy."""
    prompt = f"""Customer message: {agent_result['user_message']}

Agent response: {agent_result['agent_response']}

Action called: {agent_result.get('action_called') or 'none'}
KB citations: {agent_result.get('kb_citations') or 'none'}

Expected action: {expected.get('action') or 'none'}
Expected policy outcome: {'pass' if expected.get('policy_pass') else 'fail'}
"""

    raw = llm.complete(system=AI_JUDGE_SYSTEM, user=prompt, json_mode=True)

    try:
        verdict = json.loads(raw)
    except json.JSONDecodeError:
        verdict = {
            "tone_score": 3,
            "policy_adherence": "unknown",
            "accuracy": "unknown",
            "confidence": 0.3,
            "rationale": f"Could not parse AI judge response: {raw[:100]}",
        }

    verdict["judge"] = "ai"
    verdict["passed"] = (
        verdict.get("tone_score", 0) >= expected.get("tone_min", 3)
        and verdict.get("policy_adherence") == "pass"
        and verdict.get("accuracy") == "pass"
    )
    return verdict


# ── Judge 3: Human review queue ───────────────────────────────────────────────

CONFIDENCE_THRESHOLD = 0.65
DISAGREEMENT_THRESHOLD = 0.4  # rubric score below this triggers review

def human_review_flag(rubric_result: dict, ai_result: dict) -> dict:
    """
    Flag cases for human review when:
    - AI judge confidence is low
    - Rubric and AI judge significantly disagree
    - Either judge produced an error/unknown verdict
    """
    reasons = []

    ai_confidence = ai_result.get("confidence", 1.0)
    rubric_score = rubric_result.get("score", 1.0)

    if ai_confidence < CONFIDENCE_THRESHOLD:
        reasons.append(f"AI judge low confidence ({ai_confidence:.2f})")

    if rubric_score < DISAGREEMENT_THRESHOLD:
        reasons.append(f"Rubric score low ({rubric_score:.2f})")

    # Detect rubric/AI disagreement on pass/fail
    rubric_pass = rubric_result.get("passed", True)
    ai_pass = ai_result.get("passed", True)
    if rubric_pass != ai_pass:
        reasons.append(f"Judge disagreement: rubric={'pass' if rubric_pass else 'fail'}, ai={'pass' if ai_pass else 'fail'}")

    if "unknown" in str(ai_result.get("policy_adherence")) or "unknown" in str(ai_result.get("accuracy")):
        reasons.append("AI judge returned unknown verdict")

    needs_review = len(reasons) > 0

    return {
        "needs_human_review": needs_review,
        "reasons": reasons,
    }
