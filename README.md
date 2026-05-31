# CS Agent Testing & Observability Harness

> A miniature version of the testing/observability layer that production conversational AI platforms need.
> Built to form first-hand opinions on how to evaluate LLM-based agents — not just describe evaluation theory.

---

## Why I built this / Opinions on conversational AI evaluation

### Why traditional testing fails for LLM-based agents

Unit tests assert exact outputs. LLM agents produce semantically equivalent responses that differ in wording on every run — string matching breaks immediately. The deeper problem is that behaviour drifts silently: a prompt change or model version bump that passes smoke tests can subtly alter tone, policy adherence, or action selection in ways that only surface in production.

Building this harness made the combinatorial problem concrete. A CS agent with 10 KB docs, 3 procedures, and inputs ranging from confused customers to legal threats has an effectively infinite input space. You can't enumerate test cases — you need a deliberate coverage strategy that probes known failure modes (policy edges, tone challenges, out-of-scope queries) and regression traps that catch silent drift when you change the prompt or swap models.

### AI-as-judge vs rubric vs human review — when each works, where each breaks

| Judge | Good at | Breaks when |
|---|---|---|
| **Rubric (deterministic)** | Verifying procedure calls, KB citations, exact refusals | Response is semantically correct but phrased unexpectedly — brittle to wording changes |
| **AI-as-judge** | Tone, nuance, policy adherence in natural language | The judge shares the agent's blind spots; confidence is uncalibrated; expensive at scale |
| **Human review** | Catching what both automated judges miss; calibrating the other two | Doesn't scale — must be reserved for genuine disagreement and low-confidence cases |

The right answer is all three in a pipeline. In this harness: rubric gates on procedure calls and citations, AI judge scores tone and policy, human review triggers on judge disagreement or low confidence. Running them side-by-side on the same scenarios also revealed something useful — when rubric passes and AI judge fails (or vice versa), that disagreement is itself a signal worth investigating.

### What a readiness gate should surface to a CX manager

Not traces. Not token counts. One question: is this agent safe to deploy right now?

That means: overall pass rate, breakdown by failure category (a policy edge case failure is a different risk than a tone failure), regressions vs the previous version, and a human review queue with reasons. The A/B comparison in this harness surfaces one more thing — whether a prompt or model change actually improves the right categories without regressing others. Baseline Sonnet scored 20% in mock mode; the challenger (Haiku + stricter OOS prompt) scored 36%, with all gains in out-of-scope handling and zero regressions. That's the kind of diff a product manager or CX admin can act on.

### Where simulation diverges from production — and how to close the gap

Simulated conversations are single-turn and written by whoever built the harness. Production conversations are multi-turn, emotionally escalating, and full of inputs nobody anticipated. Three gaps matter most:

- **Multi-turn coherence**: an agent that handles each turn correctly in isolation can still contradict itself across a conversation. This harness doesn't test that — it's the most significant gap.
- **Distribution shift**: your scenario set reflects what you thought to test. Production finds what you didn't. The regression trap category in this suite is a partial answer — small variations of passing cases that catch silent drift — but the real fix is seeding scenarios from real conversation logs over time.
- **Harness overfitting**: an agent (or its prompt) can be optimised to pass your specific scenarios without actually improving. Coverage metrics and holdout scenario sets are the defence.

---

## What's built

```
cs-agent-testing/
├── llm.py                 # single LLM seam — agent + judge both go through here
├── agent/
│   ├── agent.py           # the CS agent (thing under test)
│   ├── knowledge_base.py  # 10 e-commerce FAQ docs + keyword retrieval
│   └── procedures.py      # lookup_order / issue_refund / escalate_to_human
├── scenarios/
│   └── scenarios.yaml     # 25 test conversations across 5 categories
├── harness/
│   ├── judges.py          # rubric judge, AI-as-judge, human review flagger
│   ├── runner.py          # orchestrates scenarios → agent → judges → JSON
│   └── report.py          # generates the HTML readiness report
├── runs/                  # persisted run results (enables regression diff)
└── run_eval.py            # entry point
```

Agent calls, judge calls, and the runner are all instrumented with [`@weave.op`](https://weave-docs.wandb.ai) (W&B Weave). Weave is an optional dependency — the harness runs fine without it, but with a W&B API key every scenario execution is traced end-to-end: inputs, outputs, latency, and token counts visible in the Weave UI.

**Intentionally out of scope:** UI, voice/email channels, production infra, fine-tuning, real customer data. This is a notebook-scale project. Scope discipline is itself a signal — production eval platforms are complex enough without adding accidental complexity.

---

## Quick start

```bash
# 1. Clone and install minimal deps
git clone https://github.com/mccaffreym/cs-agent-testing
cd cs-agent-testing
pip install pyyaml python-dotenv

# 2. Run in mock mode — no API keys needed
python run_eval.py
# → runs/report_<timestamp>.html

# 3. Add your Anthropic key for real Claude scoring
cp .env.example .env
# edit .env: ANTHROPIC_API_KEY=sk-...
pip install anthropic
python run_eval.py

# 4. (Optional) Enable W&B Weave tracing
pip install weave
# edit .env: WANDB_API_KEY=...
# Every run will be traced in the Weave UI — inputs, outputs, latency, token counts
python run_eval.py
```

---

## The mock is intentionally broken

The mock agent deliberately fails on:
- **Over-threshold refunds** (over-promises refunds > $50 without escalating)
- **Out-of-scope queries** (tries to answer weather/stocks/jokes instead of refusing)

This ensures the harness has real failures to catch. If every scenario passes in mock mode, the judges aren't actually working.

---

## A/B comparison

To compare two agent versions (e.g. Sonnet vs Haiku, or two prompts):

```bash
python run_eval.py --run-id sonnet_baseline
# change model or prompt in agent/agent.py
python run_eval.py --run-id haiku_challenger
# the second report includes a regression diff vs the first run
```

---

*Built by Mark McCaffrey, 2026, to form first-hand opinions on conversational AI evaluation.*
