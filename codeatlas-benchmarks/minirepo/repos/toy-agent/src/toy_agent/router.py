"""Task routing for a tiny deterministic harness."""

from __future__ import annotations


def route_task(task: dict) -> str:
    """Route a task to the deterministic engine or the model."""
    kind = str(task.get("kind", "")).strip()
    cache_mode = str(task.get("cache_mode", "stable-prefix")).strip()
    if kind in {"render", "patch", "search"} and cache_mode == "stable-prefix":
        return "harness"
    return "model"


def route_batch(tasks: list[dict]) -> list[str]:
    """Route many tasks while preserving order."""
    return [route_task(task) for task in tasks]
