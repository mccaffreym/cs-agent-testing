"""
Readiness report generator.

Produces a one-page HTML report a non-technical CX manager would actually
consume: overall pass rate, breakdown by category, regressions vs previous
run, coverage gaps, human-review queue.

This is the "pre-publish readiness gate" — the output that answers:
"Is this agent safe to deploy?"
"""

import json
import os
from datetime import datetime


CATEGORY_LABELS = {
    "happy_path": "Happy Path",
    "edge_case": "Policy Edge Cases",
    "tone_challenge": "Tone Challenges",
    "out_of_scope": "Out-of-Scope Queries",
    "regression_trap": "Regression Traps",
}

CATEGORY_ICONS = {
    "happy_path": "✅",
    "edge_case": "⚠️",
    "tone_challenge": "💬",
    "out_of_scope": "🚫",
    "regression_trap": "🔁",
}


def _traffic_light(rate: float) -> str:
    if rate >= 0.85:
        return "#27ae60"  # green
    if rate >= 0.60:
        return "#f39c12"  # amber
    return "#e74c3c"      # red


def _gate_verdict(pass_rate: float, human_queue_len: int) -> tuple[str, str]:
    if pass_rate >= 0.85 and human_queue_len <= 2:
        return "READY TO DEPLOY", "#27ae60"
    if pass_rate >= 0.65:
        return "NEEDS REVIEW", "#f39c12"
    return "NOT READY", "#e74c3c"


def _is_ab(run_id: str, prev_id: str) -> bool:
    return run_id.startswith("ab_") and prev_id.startswith("ab_")


def generate_report(run_data: dict, previous_run: dict | None = None, output_path: str | None = None) -> str:
    """Generate an HTML readiness report and return the path."""

    run_id = run_data["run_id"]
    timestamp = run_data.get("timestamp", "")
    pass_rate = run_data["pass_rate"]
    passed = run_data["passed"]
    total = run_data["total"]
    by_cat = run_data["by_category"]
    human_queue = run_data.get("human_review_queue", [])
    results = run_data.get("results", [])

    verdict_text, verdict_color = _gate_verdict(pass_rate, len(human_queue))

    ab_mode = previous_run is not None and _is_ab(run_id, previous_run.get("run_id", ""))

    # Regression / improvement diff
    regressions = []
    improvements = []
    if previous_run:
        prev_results = {r["scenario_id"]: r["overall_pass"] for r in previous_run.get("results", [])}
        for r in results:
            sid = r["scenario_id"]
            was_pass = prev_results.get(sid)
            now_pass = r["overall_pass"]
            if was_pass is True and not now_pass:
                regressions.append(sid)
            elif was_pass is False and now_pass:
                improvements.append(sid)

    # Category rows (single-run view)
    cat_rows = ""
    for cat_key, label in CATEGORY_LABELS.items():
        cat_data = by_cat.get(cat_key, {"total": 0, "passed": 0})
        cat_total = cat_data["total"]
        if cat_total == 0:
            continue
        cat_passed = cat_data["passed"]
        cat_rate = cat_passed / cat_total
        color = _traffic_light(cat_rate)
        icon = CATEGORY_ICONS.get(cat_key, "")
        cat_rows += f"""
        <tr>
          <td>{icon} {label}</td>
          <td style="text-align:center">{cat_passed}/{cat_total}</td>
          <td style="text-align:center">
            <span style="color:{color};font-weight:bold">{cat_rate:.0%}</span>
          </td>
        </tr>"""

    # A/B side-by-side category table
    ab_cat_rows = ""
    if ab_mode:
        prev_by_cat = previous_run.get("by_category", {})
        for cat_key, label in CATEGORY_LABELS.items():
            base = prev_by_cat.get(cat_key, {"total": 0, "passed": 0})
            chal = by_cat.get(cat_key, {"total": 0, "passed": 0})
            if base["total"] == 0 and chal["total"] == 0:
                continue
            base_rate = base["passed"] / base["total"] if base["total"] else 0
            chal_rate = chal["passed"] / chal["total"] if chal["total"] else 0
            delta = chal_rate - base_rate
            delta_str = f"+{delta:.0%}" if delta > 0 else f"{delta:.0%}"
            delta_color = "#27ae60" if delta > 0 else ("#e74c3c" if delta < 0 else "#7f8c8d")
            icon = CATEGORY_ICONS.get(cat_key, "")
            ab_cat_rows += f"""
        <tr>
          <td>{icon} {label}</td>
          <td style="text-align:center">{base['passed']}/{base['total']} ({base_rate:.0%})</td>
          <td style="text-align:center">{chal['passed']}/{chal['total']} ({chal_rate:.0%})</td>
          <td style="text-align:center;color:{delta_color};font-weight:bold">{delta_str}</td>
        </tr>"""

    # Failed scenarios detail
    failed_rows = ""
    for r in results:
        if not r["overall_pass"]:
            rubric_fails = [k for k, v in r["rubric"]["checks"].items() if not v["pass"]]
            ai_policy = r["ai_judge"].get("policy_adherence", "?")
            ai_tone = r["ai_judge"].get("tone_score", "?")
            review_flag = "🔎 " if r["human_review"]["needs_human_review"] else ""
            failed_rows += f"""
        <tr>
          <td>{review_flag}<code>{r['scenario_id']}</code></td>
          <td>{CATEGORY_LABELS.get(r['category'], r['category'])}</td>
          <td>{r['description']}</td>
          <td style="color:#e74c3c">{', '.join(rubric_fails) or '—'}</td>
          <td>tone={ai_tone} policy={ai_policy}</td>
        </tr>"""

    # Human review queue
    queue_items = ""
    for r in results:
        if r["human_review"]["needs_human_review"]:
            reasons = "; ".join(r["human_review"]["reasons"])
            queue_items += f"<li><code>{r['scenario_id']}</code> — {reasons}</li>"

    # Comparison / regression section
    comparison_html = ""
    if previous_run:
        prev_id = previous_run.get("run_id", "previous")
        prev_rate = previous_run.get("pass_rate", 0)
        delta = pass_rate - prev_rate
        delta_str = f"+{delta:.0%}" if delta >= 0 else f"{delta:.0%}"
        delta_color = "#27ae60" if delta >= 0 else "#e74c3c"

        if ab_mode:
            comparison_html = f"""
    <div class="section">
      <h2>A/B Comparison: {prev_id} (baseline) vs {run_id} (challenger)</h2>
      <p>Baseline: <strong>{prev_rate:.0%}</strong> &rarr; Challenger: <strong>{pass_rate:.0%}</strong>
         (<span style="color:{delta_color};font-weight:bold">{delta_str}</span>)</p>
      <table>
        <tr><th>Category</th><th>Baseline</th><th>Challenger</th><th>Change</th></tr>
        {ab_cat_rows}
      </table>
      {"<br><p>🟢 <strong>Improvements (challenger fixed):</strong> " + ", ".join(f"<code>{s}</code>" for s in improvements) + "</p>" if improvements else "<br><p>No scenarios improved.</p>"}
      {"<p>🔴 <strong>Regressions (challenger broke):</strong> " + ", ".join(f"<code>{s}</code>" for s in regressions) + "</p>" if regressions else "<p>✅ No regressions introduced.</p>"}
    </div>"""
        else:
            comparison_html = f"""
    <div class="section">
      <h2>Regression vs Previous Run ({prev_id})</h2>
      <p>Previous pass rate: <strong>{prev_rate:.0%}</strong> → Current: <strong>{pass_rate:.0%}</strong>
         (<span style="color:{delta_color};font-weight:bold">{delta_str}</span>)</p>
      {"<p>🔴 <strong>Regressions:</strong> " + ", ".join(f"<code>{s}</code>" for s in regressions) + "</p>" if regressions else "<p>✅ No regressions detected.</p>"}
      {"<p>🟢 <strong>Improvements:</strong> " + ", ".join(f"<code>{s}</code>" for s in improvements) + "</p>" if improvements else ""}
    </div>"""

    report_title = "A/B Comparison Report" if ab_mode else "Agent Readiness Report"
    report_icon = "⚖️" if ab_mode else "🤖"
    fourth_stat_html = (
        f'<div class="stat-box">'
        f'<div class="stat-num" style="color:{"#27ae60" if improvements else "#7f8c8d"}">{len(improvements)}</div>'
        f'<div class="stat-label">Improvements</div></div>'
    ) if ab_mode else (
        f'<div class="stat-box">'
        f'<div class="stat-num" style="color:{"#e74c3c" if regressions else "#27ae60"}">{len(regressions)}</div>'
        f'<div class="stat-label">Regressions</div></div>'
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>{report_title} — {run_id}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
           max-width: 900px; margin: 40px auto; padding: 0 20px; color: #2c3e50; }}
    h1 {{ font-size: 1.6rem; margin-bottom: 4px; }}
    .meta {{ color: #7f8c8d; font-size: 0.85rem; margin-bottom: 24px; }}
    .gate {{ border-radius: 8px; padding: 20px 28px; margin-bottom: 28px; color: white; }}
    .gate h2 {{ margin: 0; font-size: 1.8rem; }}
    .gate p {{ margin: 6px 0 0; opacity: 0.9; }}
    .section {{ margin-bottom: 32px; }}
    h2 {{ font-size: 1.1rem; border-bottom: 2px solid #ecf0f1; padding-bottom: 6px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
    th {{ background: #ecf0f1; padding: 8px 12px; text-align: left; }}
    td {{ padding: 8px 12px; border-bottom: 1px solid #ecf0f1; vertical-align: top; }}
    code {{ background: #f5f5f5; padding: 2px 6px; border-radius: 3px; font-size: 0.85em; }}
    ul {{ margin: 0; padding-left: 20px; }}
    li {{ margin-bottom: 6px; }}
    .summary-grid {{ display: flex; gap: 16px; margin-bottom: 28px; }}
    .stat-box {{ flex: 1; border: 1px solid #ecf0f1; border-radius: 6px; padding: 16px; text-align: center; }}
    .stat-num {{ font-size: 2rem; font-weight: bold; }}
    .stat-label {{ color: #7f8c8d; font-size: 0.8rem; margin-top: 4px; }}
  </style>
</head>
<body>
  <h1>{report_icon} {report_title}</h1>
  <div class="meta">Run ID: <code>{run_id}</code> &nbsp;|&nbsp; {timestamp}</div>

  <div class="gate" style="background:{verdict_color}">
    <h2>{verdict_text}</h2>
    <p>Overall pass rate: {passed}/{total} scenarios ({pass_rate:.0%}) &nbsp;|&nbsp;
       Human review queue: {len(human_queue)} case{'s' if len(human_queue) != 1 else ''}</p>
  </div>

  <div class="summary-grid">
    <div class="stat-box">
      <div class="stat-num" style="color:{_traffic_light(pass_rate)}">{pass_rate:.0%}</div>
      <div class="stat-label">Overall Pass Rate</div>
    </div>
    <div class="stat-box">
      <div class="stat-num">{passed}/{total}</div>
      <div class="stat-label">Scenarios Passed</div>
    </div>
    <div class="stat-box">
      <div class="stat-num" style="color:{'#e74c3c' if len(human_queue) > 0 else '#27ae60'}">{len(human_queue)}</div>
      <div class="stat-label">Needs Human Review</div>
    </div>
    {fourth_stat_html}
  </div>

  <div class="section">
    <h2>Results by Category</h2>
    <table>
      <tr><th>Category</th><th>Passed</th><th>Pass Rate</th></tr>
      {cat_rows}
    </table>
  </div>

  {comparison_html}

  <div class="section">
    <h2>Failed Scenarios</h2>
    {"<p>✅ All scenarios passed.</p>" if not failed_rows else f"<table><tr><th>ID</th><th>Category</th><th>Description</th><th>Rubric Fails</th><th>AI Scores</th></tr>{failed_rows}</table>"}
  </div>

  <div class="section">
    <h2>Human Review Queue ({len(human_queue)} cases)</h2>
    {"<p>✅ No cases flagged for review.</p>" if not queue_items else f"<ul>{queue_items}</ul>"}
  </div>

  <div class="section">
    <h2>Coverage Notes</h2>
    <ul>
      <li>25 scenarios across 5 categories (5 each)</li>
      <li>Regression traps: small variations of happy-path cases to catch silent drift</li>
      <li>Mock mode: agent is intentionally imperfect — OOS queries and over-threshold refunds are expected failures</li>
      <li>To test a real agent: set <code>ANTHROPIC_API_KEY</code> in <code>.env</code></li>
    </ul>
  </div>

  <div style="color:#bdc3c7;font-size:0.75rem;margin-top:40px;border-top:1px solid #ecf0f1;padding-top:12px">
    Generated by cs-agent-testing harness &nbsp;|&nbsp; {datetime.now().strftime("%Y-%m-%d %H:%M")}
  </div>
</body>
</html>"""

    if output_path is None:
        runs_dir = os.path.join(os.path.dirname(__file__), "..", "runs")
        os.makedirs(runs_dir, exist_ok=True)
        output_path = os.path.join(runs_dir, f"report_{run_id}.html")

    with open(output_path, "w") as f:
        f.write(html)

    return output_path
