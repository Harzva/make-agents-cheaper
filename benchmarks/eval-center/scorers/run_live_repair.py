#!/usr/bin/env python3
"""Run a Ponytail-style live code-repair matrix for AgentCheaper.

Shape: task x arm x model x repeat. Raw Claude JSON is kept under private/
while the public run directory stores sanitized metrics, hashes, validation
status, diff LOC, and claim-boundary text.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import subprocess
import textwrap
from pathlib import Path
from typing import Any

import scorecard


SUMMARY_SCHEMA = "harzva.agentcheaper.live_repair_matrix_summary.v1"
CELL_SCHEMA = "harzva.agentcheaper.live_repair_matrix_cell.v1"

TASK_IDS = ["parser-comment-whitespace", "failing-test-repair"]
ARMS = ["full_context", "codeatlas_context"]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def run_command(cmd: list[str], cwd: Path, timeout: int = 180, env: dict[str, str] | None = None) -> dict[str, Any]:
    started = _dt.datetime.now(_dt.timezone.utc)
    proc = subprocess.run(cmd, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, env=env)
    elapsed_ms = int((_dt.datetime.now(_dt.timezone.utc) - started).total_seconds() * 1000)
    return {
        "cmd": cmd,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "elapsed_ms": elapsed_ms,
    }


def task_map(root: Path) -> dict[str, dict[str, Any]]:
    manifest = read_json(root / "docs/task-suites/real-coding-ablation-v2.manifest.json")
    return {task["id"]: task for task in manifest["tasks"]}


def fixture_path(root: Path) -> Path:
    current = root / "fixtures/code-repair/real-coding-v2"
    if current.exists():
        return current
    return root / "fixtures/code-repair/real-coding-v2"


def read_fixture_file(fixture: Path, relative: str, max_chars: int = 9000) -> str:
    text = (fixture / relative).read_text(encoding="utf-8")
    return text[:max_chars]


def codeatlas_hits(root: Path, fixture: Path, query: str) -> list[dict[str, Any]]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(root / "CodeAtlas/src") + os.pathsep + env.get("PYTHONPATH", "")
    result = run_command(
        [
            "python3",
            "-m",
            "codeatlas",
            "search",
            query,
            str(fixture),
            "--top-k",
            "4",
            "--content",
            "code",
            "--json",
        ],
        cwd=root,
        timeout=60,
        env=env,
    )
    if result["returncode"] != 0:
        return []
    payload = json.loads(result["stdout"])
    return payload.get("data", {}).get("hits", [])


def prompt_for_arm(root: Path, fixture: Path, task: dict[str, Any], arm: str) -> str:
    base = task["prompt_turns"][0]
    guard = """

Benchmark rules:
- Edit only the files needed for this task.
- Keep unrelated files unchanged.
- Run the validation command before finishing.
- Do not mention private credentials or environment details.
"""
    if arm == "full_context":
        parts = [
            base,
            guard,
            "\nFull context follows.\n",
            "```rust\n// src/main.rs\n" + read_fixture_file(fixture, "src/main.rs") + "\n```",
            "```rust\n// tests/cli.rs\n" + read_fixture_file(fixture, "tests/cli.rs") + "\n```",
            "```bash\n# task-validate.sh\n" + read_fixture_file(fixture, "task-validate.sh") + "\n```",
        ]
        return "\n\n".join(parts)

    hits = codeatlas_hits(root, fixture, task["prompt_turns"][0])
    snippets = []
    for hit in hits:
        snippets.append(
            "```text\n"
            f"# {hit.get('file_path')}:{hit.get('start_line')}-{hit.get('end_line')}\n"
            f"{hit.get('chunk', '').strip()}\n"
            "```"
        )
    if not snippets:
        snippets = [
            "```rust\n// src/main.rs\n" + read_fixture_file(fixture, "src/main.rs", max_chars=4500) + "\n```",
            "```rust\n// tests/cli.rs\n" + read_fixture_file(fixture, "tests/cli.rs", max_chars=2500) + "\n```",
        ]
    return "\n\n".join([base, guard, "\nCodeAtlas compact context follows.\n", *snippets])


def parse_claude_json(raw_text: str) -> dict[str, Any]:
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError:
        return {"parse_error": True}
    usage = payload.get("usage", {})
    model_usage = payload.get("modelUsage", {})
    model_name = next(iter(model_usage), None)
    model_payload = model_usage.get(model_name, {}) if model_name else {}
    return {
        "parse_error": False,
        "is_error": bool(payload.get("is_error")),
        "provider_auth_failed": "invalid api key" in str(payload.get("result", "")).lower() or "failed to authenticate" in str(payload.get("result", "")).lower(),
        "subtype": payload.get("subtype"),
        "duration_ms": payload.get("duration_ms"),
        "duration_api_ms": payload.get("duration_api_ms"),
        "num_turns": payload.get("num_turns"),
        "stop_reason": payload.get("stop_reason"),
        "session_id_hash": hashlib.sha256(str(payload.get("session_id", "")).encode()).hexdigest() if payload.get("session_id") else None,
        "total_cost_usd": payload.get("total_cost_usd") or model_payload.get("costUSD"),
        "input_tokens": usage.get("input_tokens") or model_payload.get("inputTokens"),
        "cache_read_input_tokens": usage.get("cache_read_input_tokens") or model_payload.get("cacheReadInputTokens"),
        "cache_creation_input_tokens": usage.get("cache_creation_input_tokens") or model_payload.get("cacheCreationInputTokens"),
        "output_tokens": usage.get("output_tokens") or model_payload.get("outputTokens"),
        "model": model_name,
        "permission_denial_count": len(payload.get("permission_denials", [])),
    }


def reset_fixture(fixture: Path, task_id: str) -> None:
    result = run_command(["bash", "task-reset.sh", task_id], cwd=fixture, timeout=60)
    if result["returncode"] != 0:
        raise RuntimeError(f"fixture reset failed for {task_id}: {result['stderr']}")


def diff_metrics(fixture: Path, expected_files: list[str]) -> dict[str, Any]:
    numstat = run_command(["git", "diff", "--numstat"], cwd=fixture, timeout=30)
    names = run_command(["git", "diff", "--name-only"], cwd=fixture, timeout=30)
    status = run_command(["git", "status", "--short"], cwd=fixture, timeout=30)
    added = 0
    deleted = 0
    for line in numstat["stdout"].splitlines():
        fields = line.split("\t")
        if len(fields) >= 3:
            if fields[0].isdigit():
                added += int(fields[0])
            if fields[1].isdigit():
                deleted += int(fields[1])
    changed = [line.strip() for line in names["stdout"].splitlines() if line.strip()]
    expected = set(expected_files)
    ignored_untracked_prefixes = ("?? task-output.",)
    unrelated = []
    for line in status["stdout"].splitlines():
        path = line[3:] if len(line) > 3 else ""
        if line.startswith(ignored_untracked_prefixes):
            continue
        if path and path not in expected:
            unrelated.append(line)
    return {
        "changed_files": changed,
        "added_lines": added,
        "deleted_lines": deleted,
        "diff_loc": added + deleted,
        "git_status_short": status["stdout"],
        "unrelated_change_guard": not unrelated and set(changed).issubset(expected),
        "unrelated_changes": unrelated,
    }


def run_cell(
    root: Path,
    run_dir: Path,
    private_dir: Path,
    fixture: Path,
    task: dict[str, Any],
    arm: str,
    model: str,
    repeat: int,
    max_budget_usd: float,
    claude_settings: str | None = None,
    claude_bare: bool = False,
    effort: str | None = None,
) -> dict[str, Any]:
    task_id = task["id"]
    cell_id = f"{task_id}-{arm}-{model}-r{repeat}"
    reset_fixture(fixture, task_id)
    prompt = prompt_for_arm(root, fixture, task, arm)
    prompt_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    raw_path = private_dir / "raw" / f"{cell_id}.json"
    stderr_path = private_dir / "raw" / f"{cell_id}.stderr.txt"
    prompt_path = private_dir / "prompts" / f"{cell_id}.txt"
    prompt_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_path.write_text(prompt, encoding="utf-8")

    cmd = ["claude", "-p"]
    if claude_bare:
        cmd.append("--bare")
    if claude_settings:
        cmd.extend(["--settings", claude_settings])
    cmd.extend(["--model", model])
    if effort:
        cmd.extend(["--effort", effort])
    cmd.extend([
        "--output-format",
        "json",
        "--no-session-persistence",
        "--permission-mode",
        "bypassPermissions",
        "--max-budget-usd",
        str(max_budget_usd),
        prompt,
    ])
    started = _dt.datetime.now(_dt.timezone.utc)
    proc = subprocess.run(cmd, cwd=fixture, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    ended = _dt.datetime.now(_dt.timezone.utc)
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(proc.stdout, encoding="utf-8")
    stderr_path.write_text(proc.stderr, encoding="utf-8")
    parsed = parse_claude_json(proc.stdout)

    validation = run_command(["bash", "task-validate.sh", task_id], cwd=fixture, timeout=180)
    diff = diff_metrics(fixture, task.get("expected_files", []))
    raw_hash = sha256_bytes(proc.stdout.encode("utf-8"))
    stderr_hash = sha256_bytes(proc.stderr.encode("utf-8"))
    prompt_private_rel = rel(prompt_path, root)
    raw_private_rel = rel(raw_path, root)
    stderr_private_rel = rel(stderr_path, root)
    validation_passed = validation["returncode"] == 0
    claude_ok = proc.returncode == 0 and not parsed.get("parse_error") and not parsed.get("is_error")
    cell = {
        "schema": CELL_SCHEMA,
        "id": cell_id,
        "line": "code-repair-live",
        "task": task_id,
        "arm": arm,
        "model": model,
        "repeat": repeat,
        "startedAt": started.replace(microsecond=0).isoformat(),
        "endedAt": ended.replace(microsecond=0).isoformat(),
        "provider": "claude-code",
        "providerRawPrivate": {
            "prompt_path": prompt_private_rel,
            "raw_json_path": raw_private_rel,
            "stderr_path": stderr_private_rel,
            "prompt_sha256": prompt_hash,
            "raw_sha256": raw_hash,
            "stderr_sha256": stderr_hash,
        },
        "metrics": {
            "provider_billed_cost_usd": parsed.get("total_cost_usd"),
            "provider_duration_ms": parsed.get("duration_ms"),
            "provider_api_duration_ms": parsed.get("duration_api_ms"),
            "runner_wall_ms": int((ended - started).total_seconds() * 1000),
            "num_turns": parsed.get("num_turns"),
            "input_tokens": parsed.get("input_tokens"),
            "cache_read_input_tokens": parsed.get("cache_read_input_tokens"),
            "cache_creation_input_tokens": parsed.get("cache_creation_input_tokens"),
            "output_tokens": parsed.get("output_tokens"),
            "permission_denial_count": parsed.get("permission_denial_count"),
            "validation_passed": validation_passed,
            "claude_returncode": proc.returncode,
            "claude_subtype": parsed.get("subtype"),
            "claude_is_error": parsed.get("is_error"),
            "provider_auth_failed": parsed.get("provider_auth_failed"),
            "validation_returncode": validation["returncode"],
            "validation_elapsed_ms": validation["elapsed_ms"],
            "diff_loc": diff["diff_loc"],
            "added_lines": diff["added_lines"],
            "deleted_lines": diff["deleted_lines"],
            "changed_files": diff["changed_files"],
            "unrelated_change_guard": diff["unrelated_change_guard"],
        },
        "passed": bool(claude_ok and validation_passed and diff["unrelated_change_guard"]),
    }
    reset_fixture(fixture, task_id)
    return cell


def summarize_cells(run_dir: Path, root: Path, stamp: str, model: str, cells: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(cells)
    passed = sum(1 for cell in cells if cell["passed"])
    auth_blocked = any(cell["metrics"].get("provider_auth_failed") for cell in cells)
    provider_costs = [
        float(cell["metrics"]["provider_billed_cost_usd"])
        for cell in cells
        if cell["metrics"].get("provider_billed_cost_usd") is not None and not cell["metrics"].get("provider_auth_failed")
    ]
    cost_observable = len(provider_costs)
    unrelated_passed = sum(1 for cell in cells if cell["metrics"].get("unrelated_change_guard"))
    validation_passed = sum(1 for cell in cells if cell["metrics"].get("validation_passed"))
    by_task = {}
    by_arm = {}
    for cell in cells:
        by_task.setdefault(cell["task"], []).append(cell)
        by_arm.setdefault(cell["arm"], []).append(cell)
    efficiency_wins = 0
    comparable = 0
    for task_id, task_cells in by_task.items():
        full = next((cell for cell in task_cells if cell["arm"] == "full_context"), None)
        compact = next((cell for cell in task_cells if cell["arm"] == "codeatlas_context"), None)
        if full and compact and full["metrics"].get("provider_billed_cost_usd") is not None and compact["metrics"].get("provider_billed_cost_usd") is not None:
            comparable += 1
            if float(compact["metrics"]["provider_billed_cost_usd"]) <= float(full["metrics"]["provider_billed_cost_usd"]):
                efficiency_wins += 1
    pass_rate = passed / total if total else 0.0
    validation_rate = validation_passed / total if total else 0.0
    unrelated_rate = unrelated_passed / total if total else 0.0
    cost_observable_rate = cost_observable / total if total else 0.0
    efficiency_rate = efficiency_wins / comparable if comparable else 0.0
    raw_score = (
        45.0 * pass_rate
        + 20.0 * validation_rate
        + 15.0 * unrelated_rate
        + 10.0 * cost_observable_rate
        + 10.0 * efficiency_rate
    )
    score = min(raw_score, 88.0)
    status = "blocked" if auth_blocked else "supported_narrowly" if pass_rate == 1.0 and unrelated_rate == 1.0 and cost_observable_rate == 1.0 else "boundary"
    if auth_blocked:
        score = 0.0
    artifacts = [
        rel(run_dir / "manifest.json", root),
        rel(run_dir / "cells.jsonl", root),
        rel(run_dir / "summary.json", root),
        rel(run_dir / "claim-boundary.md", root),
    ]
    return {
        "schema": SUMMARY_SCHEMA,
        "generatedAt": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "runId": stamp,
        "matrixShape": {
            "tasks": TASK_IDS,
            "arms": ARMS,
            "models": [model],
            "repeats": 1,
        },
        "cellCount": total,
        "passed": passed,
        "validationPassed": validation_passed,
        "unrelatedGuardPassed": unrelated_passed,
        "providerCostObservable": cost_observable,
        "codeatlasCostWins": efficiency_wins,
        "codeatlasCostComparisons": comparable,
        "score": round(score, 2),
        "rawScore": round(raw_score, 2),
        "scoreCap": 88.0,
        "status": status,
        "qualityGate": f"{passed}/{total} live repair cells passed; {cost_observable}/{total} provider cost observed; {unrelated_passed}/{total} unrelated-change guards passed",
        "metrics": {
            "provider_auth_blocked": auth_blocked,
            "total_provider_billed_cost_usd": round(sum(provider_costs), 6),
            "mean_provider_billed_cost_usd": round(sum(provider_costs) / len(provider_costs), 6) if provider_costs else None,
            "mean_provider_duration_ms": round(sum(cell["metrics"].get("provider_duration_ms") or 0 for cell in cells) / total, 2) if total else None,
            "total_input_tokens": sum(int(cell["metrics"].get("input_tokens") or 0) for cell in cells),
            "total_cache_read_input_tokens": sum(int(cell["metrics"].get("cache_read_input_tokens") or 0) for cell in cells),
            "total_cache_creation_input_tokens": sum(int(cell["metrics"].get("cache_creation_input_tokens") or 0) for cell in cells),
            "total_output_tokens": sum(int(cell["metrics"].get("output_tokens") or 0) for cell in cells),
            "mean_diff_loc": round(sum(int(cell["metrics"].get("diff_loc") or 0) for cell in cells) / total, 2) if total else None,
            "pass_rate": round(pass_rate, 4),
            "validation_rate": round(validation_rate, 4),
            "unrelated_change_guard_rate": round(unrelated_rate, 4),
            "cost_observable_rate": round(cost_observable_rate, 4),
            "codeatlas_cost_win_rate": round(efficiency_rate, 4),
        },
        "artifacts": artifacts,
        "claimBoundary": "This live code-repair slice is evidence-bearing only when provider authentication succeeds. If status is blocked, the run records harness readiness but does not support a live repair quality claim.",
    }


def write_claim_boundary(path: Path, summary: dict[str, Any]) -> None:
    text = f"""# Live Code Repair Matrix Claim Boundary

Run: `{summary['runId']}`

Matrix shape: task x arm x model x repeat =
`2 x 2 x 1 x 1` for the first live repair slice.

Quality gate: {summary['qualityGate']}

Score: {summary['score']} / 100, status: `{summary['status']}`.

## Supports

- Provider-billed cost and latency are recorded for live Claude Code repair cells.
- Each measured cell runs the task validation command after the model edit.
- Diff LOC and unrelated-change guard are recorded from git state.
- Raw provider JSON is stored privately and linked by SHA-256 hash only.

## Does Not Yet Support

- Broad repair claims beyond two small Rust fixture tasks.
- Multi-model or multi-repeat statistical claims.
- SWE-bench-scale repository repair.
- Public release of raw provider JSON or full prompts.
"""
    path.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".", help="AgentCheaper workspace root")
    parser.add_argument("--stamp", default=None, help="Run stamp")
    parser.add_argument("--model", default="mimo-v2.5-pro", help="Claude Code model/route")
    parser.add_argument("--claude-settings", default=None, help="Optional Claude Code settings JSON")
    parser.add_argument("--claude-bare", action="store_true", help="Run Claude Code with --bare")
    parser.add_argument("--effort", default=None, help="Optional Claude Code effort level")
    parser.add_argument("--max-budget-usd", type=float, default=1.0, help="Per-cell Claude Code budget")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    stamp = args.stamp or _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ-live-repair-v1")
    run_dir = root / "benchmarks/eval-center/runs" / stamp
    private_dir = root / "private/eval-center-live" / stamp
    fixture = fixture_path(root)
    tasks = task_map(root)
    run_dir.mkdir(parents=True, exist_ok=True)
    private_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "schema": "harzva.agentcheaper.live_repair_matrix_manifest.v1",
        "runId": stamp,
        "generatedAt": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "runner": "benchmarks/eval-center/scorers/run_live_repair.py",
        "taskFile": "docs/task-suites/real-coding-ablation-v2.manifest.json",
        "privateRawRoot": "private/eval-center-live/<run-id>",
        "matrixShape": {
            "tasks": TASK_IDS,
            "arms": ARMS,
            "models": [args.model],
            "repeats": 1,
        },
        "perCellMaxBudgetUsd": args.max_budget_usd,
        "claudeSettings": "external-settings-file" if args.claude_settings else None,
        "claudeBare": bool(args.claude_bare),
        "effort": args.effort,
    }
    write_json(run_dir / "manifest.json", manifest)

    cells: list[dict[str, Any]] = []
    for task_id in TASK_IDS:
        for arm in ARMS:
            print(f"running {task_id} {arm} {args.model}")
            cell = run_cell(
                root,
                run_dir,
                private_dir,
                fixture,
                tasks[task_id],
                arm,
                args.model,
                1,
                args.max_budget_usd,
                claude_settings=args.claude_settings,
                claude_bare=args.claude_bare,
                effort=args.effort,
            )
            cells.append(cell)
            write_jsonl(run_dir / "cells.jsonl", cells)
            if cell["metrics"].get("provider_auth_failed"):
                print("provider authentication failed; stopping live matrix early")
                break
        if cells and cells[-1]["metrics"].get("provider_auth_failed"):
            break

    summary = summarize_cells(run_dir, root, stamp, args.model, cells)
    write_json(run_dir / "summary.json", summary)
    write_claim_boundary(run_dir / "claim-boundary.md", summary)
    print(json.dumps({
        "run": rel(run_dir, root),
        "privateRawRoot": rel(private_dir, root),
        "cells": len(cells),
        "passed": summary["passed"],
        "score": summary["score"],
        "status": summary["status"],
        "totalProviderBilledCostUsd": summary["metrics"]["total_provider_billed_cost_usd"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
