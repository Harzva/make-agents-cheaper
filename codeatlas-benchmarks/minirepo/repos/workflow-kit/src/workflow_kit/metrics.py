"""Benchmark metric serialization."""

from __future__ import annotations

import json


def export_metric_rows(rows: list[dict]) -> str:
    """Serialize benchmark rows as JSONL while preserving failure category."""
    lines: list[str] = []
    for row in rows:
        payload = {
            "task": row.get("task"),
            "status": row.get("status", "unknown"),
            "tokens": int(row.get("tokens", 0)),
            "latency_ms": int(row.get("latency_ms", 0)),
            "failure_category": row.get("failure_category", ""),
        }
        lines.append(json.dumps(payload, sort_keys=True))
    return "\n".join(lines) + ("\n" if lines else "")


def failure_categories(rows: list[dict]) -> set[str]:
    """Collect named failure categories from unsuccessful rows."""
    return {
        str(row.get("failure_category"))
        for row in rows
        if row.get("status") != "ok" and row.get("failure_category")
    }
