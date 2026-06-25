"""Execution-lane planning for deterministic harness work."""

from __future__ import annotations


DETERMINISTIC_KINDS = {"validate", "patch", "render", "cache", "metrics"}


def choose_execution_lane(task: dict, policy: dict) -> str:
    """Choose harness when deterministic work can be validated locally."""
    kind = str(task.get("kind", "")).strip()
    local_validation = bool(policy.get("local_validation", False))
    budget_ms = int(policy.get("deterministic_budget_ms", 0))
    if kind in DETERMINISTIC_KINDS and local_validation and budget_ms >= 10:
        return "harness"
    return str(policy.get("default_lane", "model"))


def plan_batch(tasks: list[dict], policy: dict) -> list[str]:
    """Plan many tasks without reordering them."""
    return [choose_execution_lane(task, policy) for task in tasks]
