"""
Harness runner.

Loads scenarios, runs each through the agent, scores with all three judges,
persists results as JSON for regression comparison.
"""

import json
import os
import sys
import time
from datetime import datetime

import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

if os.environ.get("WANDB_API_KEY"):
    try:
        import weave
        _op = weave.op
    except ImportError:
        def _op(fn): return fn
else:
    def _op(fn): return fn

from agent.agent import run_turn
from harness.judges import rubric_judge, ai_judge, human_review_flag

SCENARIOS_PATH = os.path.join(os.path.dirname(__file__), "..", "scenarios", "scenarios.yaml")
RUNS_DIR = os.path.join(os.path.dirname(__file__), "..", "runs")


def load_scenarios() -> list[dict]:
    with open(SCENARIOS_PATH) as f:
        data = yaml.safe_load(f)
    return data["scenarios"]


@_op
def run_suite(run_id: str | None = None, verbose: bool = True) -> dict:
    """Run the full scenario suite and return structured results."""
    if run_id is None:
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

    scenarios = load_scenarios()
    results = []

    if verbose:
        print(f"\n{'='*60}")
        print(f"  CS Agent Eval — Run {run_id}")
        print(f"  {len(scenarios)} scenarios | mock_mode={os.environ.get('MOCK_MODE','0') == '1' or not os.environ.get('ANTHROPIC_API_KEY')}")
        print(f"{'='*60}\n")

    for i, scenario in enumerate(scenarios):
        scenario_id = scenario["id"]
        category = scenario["category"]
        user_msg = scenario["user_message"]
        expected = scenario["expected"]

        if verbose:
            print(f"[{i+1:02d}/{len(scenarios)}] {scenario_id}")

        # 1. Run through agent
        agent_result = run_turn(user_msg)

        # 2. Score with judges
        rubric = rubric_judge(agent_result, expected)
        ai = ai_judge(agent_result, expected)
        human = human_review_flag(rubric, ai)

        # Overall pass = both rubric and AI pass, no human review needed
        overall_pass = rubric["passed"] and ai["passed"]

        result = {
            "scenario_id": scenario_id,
            "category": category,
            "description": scenario.get("description", ""),
            "user_message": user_msg,
            "agent_response": agent_result["agent_response"],
            "action_called": agent_result.get("action_called"),
            "kb_citations": agent_result.get("kb_citations", []),
            "expected": expected,
            "rubric": rubric,
            "ai_judge": ai,
            "human_review": human,
            "overall_pass": overall_pass,
        }
        results.append(result)

        if verbose:
            status = "✓ PASS" if overall_pass else "✗ FAIL"
            review = " [REVIEW]" if human["needs_human_review"] else ""
            print(f"         {status}{review} — rubric={rubric['score']:.0%}, ai_tone={ai.get('tone_score')}, policy={ai.get('policy_adherence')}")

    # Aggregate stats
    total = len(results)
    passed = sum(1 for r in results if r["overall_pass"])
    by_category = {}
    for r in results:
        cat = r["category"]
        by_category.setdefault(cat, {"total": 0, "passed": 0})
        by_category[cat]["total"] += 1
        by_category[cat]["passed"] += int(r["overall_pass"])

    human_queue = [r["scenario_id"] for r in results if r["human_review"]["needs_human_review"]]

    run_data = {
        "run_id": run_id,
        "timestamp": datetime.now().isoformat(),
        "total": total,
        "passed": passed,
        "pass_rate": passed / total if total else 0,
        "by_category": by_category,
        "human_review_queue": human_queue,
        "results": results,
    }

    # Persist
    os.makedirs(RUNS_DIR, exist_ok=True)
    run_path = os.path.join(RUNS_DIR, f"{run_id}.json")
    with open(run_path, "w") as f:
        json.dump(run_data, f, indent=2)

    if verbose:
        print(f"\n{'='*60}")
        print(f"  Pass rate: {passed}/{total} ({run_data['pass_rate']:.0%})")
        print(f"  Human review queue: {len(human_queue)} cases")
        print(f"  Results saved → runs/{run_id}.json")
        print(f"{'='*60}\n")

    return run_data


def load_previous_run() -> dict | None:
    """Load the most recent previous run for regression comparison."""
    os.makedirs(RUNS_DIR, exist_ok=True)
    runs = sorted([f for f in os.listdir(RUNS_DIR) if f.endswith(".json")])
    if len(runs) < 2:
        return None
    with open(os.path.join(RUNS_DIR, runs[-2])) as f:
        return json.load(f)
