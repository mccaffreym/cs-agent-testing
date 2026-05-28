"""
run_eval.py — main entry point for the CS agent eval harness.

Usage:
  python run_eval.py                  # mock mode, auto run ID
  python run_eval.py --run-id my_run  # named run (e.g. for A/B comparison)
  python run_eval.py --no-report      # skip HTML report generation

Set ANTHROPIC_API_KEY in .env (or environment) to run against real Claude.
Default (no key): runs in mock mode — deterministic, no API calls needed.
"""

import argparse
import os
import sys
from dotenv import load_dotenv

load_dotenv()

if os.environ.get("WANDB_API_KEY"):
    try:
        import weave
        weave.init("cs-agent-testing")
    except Exception:
        pass

from harness.runner import run_suite, load_previous_run
from harness.report import generate_report


def main():
    parser = argparse.ArgumentParser(description="CS Agent Eval Harness")
    parser.add_argument("--run-id", help="Optional run ID (default: timestamp)")
    parser.add_argument("--no-report", action="store_true", help="Skip HTML report generation")
    parser.add_argument("--quiet", action="store_true", help="Suppress per-scenario output")
    args = parser.parse_args()

    run_data = run_suite(run_id=args.run_id, verbose=not args.quiet)

    if not args.no_report:
        previous = load_previous_run()
        report_path = generate_report(run_data, previous_run=previous)
        print(f"  Readiness report → {report_path}\n")


if __name__ == "__main__":
    main()
