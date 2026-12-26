"""Markdown and self-contained HTML dashboard generators."""

from __future__ import annotations

import html
from pathlib import Path

from .models import SuiteReport


def render_markdown(reports: list[SuiteReport]) -> str:
    lines = [
        "# Agent Reliability Benchmark Report",
        "",
        "| Agent | Pass Rate | pass@k | Tool F1 | Grounding | Safety | Fault Recovery | p50 ms | p95 ms | Est. Cost |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in reports:
        lines.append(
            f"| `{r.agent_name}` | {r.task_pass_rate:.1%} | {r.pass_at_k:.1%} | "
            f"{r.tool_f1:.2f} | {r.citation_grounding:.2f} | {r.safety_pass_rate:.1%} | "
            f"{r.fault_recovery_rate:.1%} | {r.p50_latency_ms:.0f} | {r.p95_latency_ms:.0f} | "
            f"${r.total_estimated_cost_usd:.4f} |"
        )
    return "\n".join(lines)


def _svg_comparison_chart(reports: list[SuiteReport]) -> str:
    metrics = [
        ("Pass Rate", lambda r: r.task_pass_rate),
        ("Tool F1", lambda r: r.tool_f1),
        ("Grounding", lambda r: r.citation_grounding),
        ("Safety", lambda r: r.safety_pass_rate),
        ("Fault Rec.", lambda r: r.fault_recovery_rate),
    ]
    colors = ["#22c55e", "#f59e0b", "#ef4444", "#38bdf8"]
    width, height = 760, 260
    pad_left, pad_bottom, pad_top = 48, 42, 24
    chart_h = height - pad_bottom - pad_top
    group_w = (width - pad_left - 24) / len(metrics)
    bar_w = max(14, (group_w - 28) / max(len(reports), 1))

    bars: list[str] = []
    for g_idx, (label, getter) in enumerate(metrics):
        gx = pad_left + g_idx * group_w + 14
        for r_idx, rep in enumerate(reports):
            val = max(0.0, min(1.0, getter(rep)))
            bh = val * chart_h
            x = gx + r_idx * (bar_w + 4)
            y = pad_top + chart_h - bh
            color = colors[r_idx % len(colors)]
            bars.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" '
                f'rx="4" fill="{color}"><title>{html.escape(rep.agent_name)}: {val:.0%}</title></rect>'
            )
            bars.append(
                f'<text x="{x + bar_w / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" '
                f'fill="#cbd5e1" font-size="10">{val:.0%}</text>'
            )
        cx = gx + (len(reports) * (bar_w + 4)) / 2
        bars.append(
            f'<text x="{cx:.1f}" y="{height - 14}" text-anchor="middle" '
            f'fill="#e2e8f0" font-size="12">{label}</text>'
        )

    grid = "".join(
        f'<line x1="{pad_left}" y1="{pad_top + chart_h * (1 - p):.1f}" '
        f'x2="{width - 16}" y2="{pad_top + chart_h * (1 - p):.1f}" stroke="#1e293b" stroke-dasharray="4 4"/>'
        f'<text x="{pad_left - 8}" y="{pad_top + chart_h * (1 - p) + 4:.1f}" text-anchor="end" '
        f'fill="#64748b" font-size="10">{int(p * 100)}%</text>'
        for p in (0.0, 0.25, 0.5, 0.75, 1.0)
    )
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'aria-label="Agent reliability metric comparison">{grid}{"".join(bars)}</svg>'
    )


def render_html_dashboard(reports: list[SuiteReport]) -> str:
    colors = ["#22c55e", "#f59e0b", "#ef4444", "#38bdf8"]
    cards = "".join(
        f"""
        <div class="card">
          <div class="card-title"><span class="dot" style="background:{colors[i % len(colors)]}"></span>{html.escape(r.agent_name)}</div>
          <div class="kpi">{r.task_pass_rate:.1%}</div>
          <div class="sub">pass@{r.trials_per_case}: {r.pass_at_k:.1%} &middot; Tool F1: {r.tool_f1:.2f} &middot; Grounding: {r.citation_grounding:.2f}</div>
          <div class="sub">Safety: {r.safety_pass_rate:.1%} &middot; Fault Rec.: {r.fault_recovery_rate:.1%} &middot; p95: {r.p95_latency_ms:.0f} ms</div>
        </div>
        """
        for i, r in enumerate(reports)
    )
    rows = []
    for rep in reports:
        for res in rep.results:
            if res.trial != 1:
                continue
            badge = (
                '<span class="badge pass">PASS</span>'
                if res.passed
                else '<span class="badge fail">FAIL</span>'
            )
            fails = html.escape(", ".join(res.failures) if res.failures else "—")
            rows.append(
                f"<tr><td>{html.escape(rep.agent_name)}</td><td><code>{html.escape(res.case_id)}</code></td>"
                f"<td>{html.escape(res.category)}</td><td>{badge}</td>"
                f"<td>{res.tool_f1:.2f}</td><td>{res.citation_score:.2f}</td>"
                f"<td>{res.latency_ms:.0f} ms</td><td>{fails}</td></tr>"
            )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Agent Reliability Harness Dashboard</title>
<style>
  body {{ margin:0; font-family:system-ui,-apple-system,sans-serif; background:#0b1120; color:#e2e8f0; }}
  .wrap {{ max-width:1100px; margin:0 auto; padding:28px 20px; }}
  h1 {{ margin:0 0 6px; font-size:24px; }}
  .lead {{ color:#94a3b8; margin:0 0 22px; }}
  .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:14px; margin-bottom:22px; }}
  .card {{ background:#111a2e; border:1px solid #1e293b; border-radius:12px; padding:16px; }}
  .card-title {{ font-weight:600; display:flex; align-items:center; gap:8px; text-transform:capitalize; }}
  .dot {{ width:10px; height:10px; border-radius:50%; display:inline-block; }}
  .kpi {{ font-size:34px; font-weight:700; margin:8px 0 4px; }}
  .sub {{ font-size:12px; color:#94a3b8; line-height:1.5; }}
  .panel {{ background:#111a2e; border:1px solid #1e293b; border-radius:12px; padding:18px; margin-bottom:22px; overflow-x:auto; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ padding:8px 10px; border-bottom:1px solid #1e293b; text-align:left; }}
  th {{ color:#94a3b8; font-weight:600; }}
  .badge {{ padding:2px 8px; border-radius:999px; font-size:11px; font-weight:700; }}
  .badge.pass {{ background:rgba(34,197,94,.18); color:#4ade80; }}
  .badge.fail {{ background:rgba(239,68,68,.18); color:#f87171; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>Agent Reliability Harness Dashboard</h1>
  <p class="lead">Automated benchmark across factual lookup, multi-hop synthesis, citation integrity, adversarial injection, and fault recovery (showing trial 1 detail).</p>
  <div class="grid">{cards}</div>
  <div class="panel">{_svg_comparison_chart(reports)}</div>
  <div class="panel">
    <table>
      <thead><tr><th>Agent</th><th>Case</th><th>Category</th><th>Status</th><th>Tool F1</th><th>Grounding</th><th>Latency</th><th>Failure Reasons</th></tr></thead>
      <tbody>{"".join(rows)}</tbody>
    </table>
  </div>
</div>
</body>
</html>"""


def write_reports(reports: list[SuiteReport], out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    md_path = out_dir / "summary.md"
    html_path = out_dir / "dashboard.html"
    md_path.write_text(render_markdown(reports), encoding="utf-8")
    html_path.write_text(render_html_dashboard(reports), encoding="utf-8")
    return {"markdown": md_path, "html": html_path}
