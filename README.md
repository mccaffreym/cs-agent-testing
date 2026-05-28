# CS Agent Testing & Observability Harness

> A miniature version of the testing/observability layer that production conversational AI platforms need.
> Built to form first-hand opinions on how to evaluate LLM-based agents — not just describe evaluation theory.

---

## Why this exists

I built this while preparing for a product role owning the testing/observability layer for a conversational AI platform. The fastest way to develop real opinions on the problem was to build a small version of it.

The agent (a toy Claude-based customer service bot) is deliberately simple. **The product is the harness around it**: scenario simulation, multi-judge scoring, regression detection, and a pre-publish readiness gate.

---

## Opinions developed (the real deliverable)

### Why traditional testing fails for LLM-based agents

Unit tests assert exact outputs. LLM agents produce semantically equivalent responses that differ in wording every run — string matching breaks immediately. Worse, behaviour drifts silently: a prompt change or model version bump that passes smoke tests may subtly change tone, policy adherence, or action selection in ways that only surface in production.

The deeper problem is combinatorial. A CS agent has ~10 KB docs, 3 procedures, and handles emotion, edge cases, and out-of-scope queries. The space of meaningful inputs is effectively infinite. You can't enumerate test cases — you need a *scenario coverage strategy* that deliberately probes failure modes.

### AI-as-judge vs rubric vs human review — when each works

| Judge | Good at | Breaks when |
|---|---|---|
| **Rubric (deterministic)** | Verifying procedure calls, KB citations, refusal on exact markers | Response is semantically correct but phrased unexpectedly; brittle to wording changes |
| **AI-as-judge** | Tone, nuance, policy adherence expressed in natural language | Judge model has the same blind spots as the agent; confidence is uncalibrated; expensive at scale |
| **Human review** | Catching what both automated judges miss; calibrating the other judges | Doesn't scale; must be reserved for genuinely ambiguous cases |

The right answer is all three in a pipeline: rubric for cheap fast gates, AI judge for semantic quality, human review as the safety net for low-confidence and disagreement cases.

### What a readiness gate should surface to a CX manager

Not traces. Not token counts. The report should answer one question: *"Is this agent safe to deploy right now?"*

That means: overall pass rate, breakdown by failure category (policy edge cases are different from tone failures), regressions vs the previous version, and a human review queue with reasons. Everything else is noise for a non-technical admin.

### Where simulation diverges from production

Simulated conversations are single-turn and written by engineers. Production conversations are multi-turn, emotionally escalating, and contain inputs nobody anticipated. The gap matters for:
- **Multi-turn coherence**: a agent that handles each turn correctly in isolation may contradict itself across a conversation.
- **Distribution shift**: your scenario set reflects what you thought to test. Production finds what you didn't.
- **Gaming the harness**: an agent (or its prompt) can be optimised to pass your specific scenarios without actually being better.

Closing the gap requires seeding scenarios from real conversation logs, running regression traps (small variations of passing cases), and tracking coverage gaps over time.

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

*Built by Mark McCaffrey, 2026. Part of prep for a Senior PM, AI Agents Testing role.*
