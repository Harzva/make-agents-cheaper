"""Report rendering for benchmark results."""

from __future__ import annotations


def render_report(rows: list[dict]) -> str:
    """Render a small Markdown report from metric rows."""
    lines = ["# Benchmark Report", "", "| task | status | tokens |", "| --- | --- | ---: |"]
    for row in rows:
        lines.append(f"| {row['task']} | {row['status']} | {row['tokens']} |")
    return "\n".join(lines) + "\n"


def summarize_failures(rows: list[dict]) -> list[str]:
    """Return failure task ids so negative results stay visible."""
    return [str(row["task"]) for row in rows if row.get("status") != "ok"]
