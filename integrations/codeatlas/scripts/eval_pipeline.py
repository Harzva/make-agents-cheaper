#!/usr/bin/env python3
"""Evaluation pipeline for reproducible and reviewable CodeAtlas benchmarks."""

from __future__ import annotations

import argparse
import json
import hashlib
import os
import platform
import shlex
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean, median, pstdev
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ABLATION_ROOT = Path.home() / "hzh" / "item_bo" / "repohub" / "ablation"
DEFAULT_QUERY_PLAN = PROJECT_ROOT / "scripts" / "ablation_queries.json"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / ".codeatlas" / "reports"
DEFAULT_OUTPUT_PREFIX = "ablation-eval"
DEFAULT_ITERATIONS = 2
DEFAULT_TOP_K = 5
DEFAULT_TIMEOUT = 30.0
DEFAULT_MCP_TIMEOUT = 25.0
DEFAULT_PERF_QUERIES = ["search", "map", "documentation"]
DEFAULT_PAIRWISE_BASELINE = "rg_read"
DEFAULT_PAIRWISE_MIN_SAMPLES = 20
PIPELINE_VERSION = "1.0.0"

sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
import ablation_benchmark as ab


def _iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _sha256_file(path: Path) -> str | None:
    if not path.exists():
        return None
    h = hashlib.sha256()
    try:
        h.update(path.read_bytes())
        return h.hexdigest()
    except Exception:
        return None


def _num_stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "p50": None,
            "p95": None,
            "p99": None,
            "min": None,
            "max": None,
            "stdev": None,
        }
    sorted_values = sorted(values)
    return {
        "count": len(sorted_values),
        "mean": float(mean(sorted_values)),
        "median": float(median(sorted_values)),
        "p50": float(sorted_values[int((len(sorted_values) - 1) * 0.50)]),
        "p95": float(sorted_values[int((len(sorted_values) - 1) * 0.95)]),
        "p99": float(sorted_values[int((len(sorted_values) - 1) * 0.99)]),
        "min": float(sorted_values[0]),
        "max": float(sorted_values[-1]),
        "stdev": float(pstdev(sorted_values)) if len(sorted_values) > 1 else 0.0,
    }


def _safe_percentage(values: list[float]) -> dict[str, Any]:
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "p50": None,
            "p95": None,
            "min": None,
            "max": None,
        }
    return {
        "count": len(values),
        "mean": float(mean(values)),
        "median": float(median(values)),
        "p50": float(sorted(values)[int((len(values) - 1) * 0.50)]),
        "p95": float(sorted(values)[int((len(values) - 1) * 0.95)]),
        "min": float(min(values)),
        "max": float(max(values)),
    }


def _which(command_name: str) -> str | None:
    path = os.environ.get("PATH", "")
    for directory in path.split(os.pathsep):
        candidate = Path(directory) / command_name
        if candidate.exists() and os.access(candidate, os.X_OK):
            return str(candidate)
        if os.name == "nt":
            exe = candidate.with_suffix(".exe")
            if exe.exists() and os.access(exe, os.X_OK):
                return str(exe)
    return None


def _importlib_available(module_name: str) -> bool:
    try:
        import importlib.util

        return importlib.util.find_spec(module_name) is not None
    except Exception:
        return False


def _collect_environment() -> dict[str, Any]:
    try:
        git = subprocess.check_output(
            ["git", "-C", str(PROJECT_ROOT), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        git = ""

    return {
        "project_root": str(PROJECT_ROOT),
        "git_commit": git,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "codeatlas_python": sys.executable,
        "uv_available": bool(_which("uv")),
        "rg_available": bool(_which("rg")),
        "npx_available": bool(_which("npx")),
        "mcp_sdk_available": bool(_importlib_available("mcp")),
    }


def _flatten_task_results(payload: dict[str, Any], iteration: int, iteration_run_id: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for result in payload.get("results", []):
        for baseline_name, baseline_result in result.get("baselines", {}).items():
            overlap = baseline_result.get("top_k_overlap") if isinstance(baseline_result, dict) else None
            rows.append(
                {
                    "run_id": payload.get("run_id", ""),
                    "iteration": iteration,
                    "iteration_run_id": iteration_run_id,
                    "repo": result.get("repo", ""),
                    "task_id": result.get("task_id", ""),
                    "category": result.get("category", ""),
                    "query": result.get("query", ""),
                    "query_top_k": _safe_int(result.get("query_top_k")),
                    "baseline": baseline_name,
                    "status": baseline_result.get("status", "error"),
                    "elapsed_ms": _safe_int(baseline_result.get("elapsed_ms")),
                    "result_count": _safe_int(baseline_result.get("result_count")),
                    "estimated_tokens": _safe_int(baseline_result.get("estimated_tokens")),
                    "precision_at_k": _safe_float(baseline_result.get("precision_at_k")),
                    "recall_at_k": _safe_float(baseline_result.get("recall_at_k")),
                    "first_relevant_rank": _safe_int(baseline_result.get("first_relevant_rank")),
                    "top_k_overlap": overlap if isinstance(overlap, dict) else None,
                    "relevant_patterns": _safe_int(baseline_result.get("relevant_patterns")),
                    "error": baseline_result.get("error"),
                }
            )
    return rows


def _aggregate_by_baseline(rows: list[dict[str, Any]]) -> dict[str, Any]:
    buckets: dict[str, Any] = {}
    for row in rows:
        baseline = str(row["baseline"])
        bucket = buckets.setdefault(
            baseline,
            {
                "status": Counter(),
                "elapsed_ms": [],
                "estimated_tokens": [],
                "precision_at_k": [],
                "recall_at_k": [],
                "first_relevant_rank": [],
                "top_k_overlap": [],
                "unavailable_reasons": Counter(),
                "unavailable_examples": [],
                "task_rows": 0,
            },
        )
        bucket["task_rows"] += 1
        bucket["status"][str(row.get("status", "error"))] += 1
        if row.get("status") == "ok":
            if row.get("elapsed_ms") is not None:
                bucket["elapsed_ms"].append(float(row["elapsed_ms"]))
            if row.get("estimated_tokens") is not None:
                bucket["estimated_tokens"].append(float(row["estimated_tokens"]))
            if row.get("precision_at_k") is not None:
                bucket["precision_at_k"].append(float(row["precision_at_k"]))
            if row.get("recall_at_k") is not None:
                bucket["recall_at_k"].append(float(row["recall_at_k"]))
            if row.get("first_relevant_rank") is not None:
                bucket["first_relevant_rank"].append(float(row["first_relevant_rank"]))
            overlap = row.get("top_k_overlap") or {}
            overlap_rate = overlap.get("overlap_rate")
            if overlap_rate is not None:
                try:
                    bucket["top_k_overlap"].append(float(overlap_rate) * 100.0)
                except (TypeError, ValueError):
                    pass
        elif row.get("status") == "unavailable":
            reason = str(row.get("error") or "").strip() or "unavailable (reason not captured)"
            bucket["unavailable_reasons"][reason] += 1
            if len(bucket["unavailable_examples"]) < 10:
                bucket["unavailable_examples"].append(
                    {
                        "run_id": row.get("run_id", ""),
                        "task_id": row.get("task_id", ""),
                        "iteration": row.get("iteration", ""),
                        "reason": reason,
                    }
                )

    for baseline, item in buckets.items():
        status = dict(item.pop("status"))
        item["status"] = status
        item["tasks"] = item.pop("task_rows")
        item["ok"] = status.get("ok", 0)
        item["unavailable"] = status.get("unavailable", 0)
        item["error"] = status.get("error", 0)
        reasons_counter = item.pop("unavailable_reasons")
        item["unavailable_reasons"] = [
            {"reason": reason, "count": int(count)} for reason, count in sorted(
                reasons_counter.items(),
                key=lambda kv: (-kv[1], kv[0]),
            )
        ]
        item["success_rate"] = round(item["ok"] * 100 / item["tasks"], 2) if item["tasks"] else 0.0
        item["elapsed_ms_stats"] = _num_stats(item.pop("elapsed_ms"))
        item["estimated_tokens_stats"] = _num_stats(item.pop("estimated_tokens"))
        item["precision_at_k_stats"] = _safe_percentage(item.pop("precision_at_k"))
        item["recall_at_k_stats"] = _safe_percentage(item.pop("recall_at_k"))
        item["first_relevant_rank_stats"] = _num_stats(item.pop("first_relevant_rank"))
        item["top_k_overlap_pct_stats"] = _safe_percentage(item.pop("top_k_overlap"))
    return buckets


def _aggregate_by_category(rows: list[dict[str, Any]]) -> dict[str, Any]:
    buckets: dict[str, Any] = {}
    for row in rows:
        category = str(row.get("category") or "general")
        bucket = buckets.setdefault(
            category,
            {
                "status": Counter(),
                "rows": 0,
                "elapsed_ms": [],
                "estimated_tokens": [],
                "precision_at_k": [],
                "recall_at_k": [],
            },
        )
        bucket["rows"] += 1
        bucket["status"][str(row.get("status", "error"))] += 1
        if row.get("status") == "ok":
            if row.get("elapsed_ms") is not None:
                bucket["elapsed_ms"].append(float(row["elapsed_ms"]))
            if row.get("estimated_tokens") is not None:
                bucket["estimated_tokens"].append(float(row["estimated_tokens"]))
            if row.get("precision_at_k") is not None:
                bucket["precision_at_k"].append(float(row["precision_at_k"]))
            if row.get("recall_at_k") is not None:
                bucket["recall_at_k"].append(float(row["recall_at_k"]))

    for category, item in buckets.items():
        status = dict(item.pop("status"))
        item["status"] = status
        item["ok"] = status.get("ok", 0)
        item["error"] = status.get("error", 0)
        item["unavailable"] = status.get("unavailable", 0)
        item["success_rate"] = round(item["ok"] * 100 / item["rows"], 2) if item["rows"] else 0.0
        item["elapsed_ms_stats"] = _num_stats(item.pop("elapsed_ms"))
        item["estimated_tokens_stats"] = _num_stats(item.pop("estimated_tokens"))
        item["precision_at_k_stats"] = _safe_percentage(item.pop("precision_at_k"))
        item["recall_at_k_stats"] = _safe_percentage(item.pop("recall_at_k"))
    return buckets


def _aggregate_by_repo(rows: list[dict[str, Any]]) -> dict[str, Any]:
    buckets: dict[str, Any] = {}
    for row in rows:
        repo = str(row.get("repo") or "")
        if not repo:
            continue
        bucket = buckets.setdefault(
            repo,
            {
                "rows": 0,
                "status": Counter(),
                "signatures": set(),
            },
        )
        bucket["rows"] += 1
        bucket["status"][str(row.get("status", "error"))] += 1
        bucket["signatures"].add(f"{row.get('task_id')}|{row.get('query_top_k')}|{row.get('baseline')}")

    out: dict[str, Any] = {}
    for repo, item in buckets.items():
        status = dict(item.pop("status"))
        item["status"] = status
        ok = status.get("ok", 0)
        rows = item.get("rows", 0)
        item["rows"] = rows
        item["ok"] = ok
        item["unavailable"] = status.get("unavailable", 0)
        item["error"] = status.get("error", 0)
        item["completed_rate"] = round(ok * 100 / rows, 2) if rows else 0.0
        item["task_signatures"] = len(item.pop("signatures"))
        out[repo] = item
    return out


def _pairwise_advantage(rows: list[dict[str, Any]], baseline_ref: str = "rg_read") -> list[dict[str, Any]]:
    grouped = defaultdict(lambda: {"codeatlas": None, "others": {}})
    for row in rows:
        key = (str(row.get("repo") or ""), str(row.get("task_id") or ""), str(row.get("category") or ""), _safe_int(row.get("query_top_k")))
        bucket = grouped[key]
        baseline = str(row.get("baseline"))
        if baseline == "codeatlas":
            bucket["codeatlas"] = row
        else:
            bucket["others"].setdefault(baseline, []).append(row)

    samples: list[dict[str, Any]] = []
    for key, item in grouped.items():
        code_row = item["codeatlas"]
        if code_row is None or code_row.get("status") != "ok":
            continue
        for baseline_name, rows_for_baseline in item["others"].items():
            if baseline_name != baseline_ref:
                continue
            for baseline_row in rows_for_baseline:
                if baseline_row.get("status") != "ok":
                    continue
                code_elapsed = code_row.get("elapsed_ms") or 0
                baseline_elapsed = baseline_row.get("elapsed_ms") or 0
                code_tokens = code_row.get("estimated_tokens") or 0
                baseline_tokens = baseline_row.get("estimated_tokens") or 0
                time_delta = float(baseline_elapsed - code_elapsed)
                token_delta = float(baseline_tokens - code_tokens)
                token_delta_pct = (token_delta / baseline_tokens * 100.0) if baseline_tokens else 0.0
                samples.append(
                    {
                        "repo": key[0],
                        "task_id": key[1],
                        "category": key[2],
                        "top_k": key[3],
                        "baseline": baseline_name,
                        "baseline_ref": baseline_ref,
                        "time_delta_ms": time_delta,
                        "time_delta_pct": (time_delta / baseline_elapsed * 100.0) if baseline_elapsed else 0.0,
                        "baseline_elapsed_ms": baseline_elapsed,
                        "codeatlas_elapsed_ms": code_elapsed,
                        "baseline_tokens": baseline_tokens,
                        "codeatlas_tokens": code_tokens,
                        "token_delta": token_delta,
                        "token_delta_pct": token_delta_pct,
                    }
                )
                break

    grouped_stats: dict[str, Any] = {}
    for sample in samples:
        baseline_name = sample["baseline"]
        bucket = grouped_stats.setdefault(
            baseline_name,
            {
                "count": 0,
                "time_delta_ms": [],
                "time_delta_pct": [],
                "token_delta": [],
                "token_delta_pct": [],
                "baseline_elapsed_ms": [],
                "codeatlas_elapsed_ms": [],
                "baseline_tokens": [],
                "codeatlas_tokens": [],
            },
        )
        bucket["count"] += 1
        bucket["time_delta_ms"].append(float(sample["time_delta_ms"]))
        bucket["time_delta_pct"].append(float(sample["time_delta_pct"]))
        bucket["baseline_elapsed_ms"].append(float(sample["baseline_elapsed_ms"]))
        bucket["codeatlas_elapsed_ms"].append(float(sample["codeatlas_elapsed_ms"]))
        bucket["baseline_tokens"].append(float(sample["baseline_tokens"]))
        bucket["codeatlas_tokens"].append(float(sample["codeatlas_tokens"]))
        if sample["token_delta"] is not None:
            bucket["token_delta"].append(float(sample["token_delta"]))
        if sample["token_delta_pct"] is not None:
            bucket["token_delta_pct"].append(float(sample["token_delta_pct"]))

    out: list[dict[str, Any]] = []
    for baseline_name, values in grouped_stats.items():
        out.append(
            {
                "baseline": baseline_name,
                "vs": baseline_ref,
                "count": int(values["count"]),
                "time_delta_ms_stats": _num_stats(values["time_delta_ms"]),
                "time_delta_pct_stats": _num_stats(values["time_delta_pct"]),
                "token_delta_stats": _num_stats(values["token_delta"]),
                "token_delta_pct_stats": _safe_percentage(values["token_delta_pct"]),
                "baseline_elapsed_ms_stats": _num_stats(values["baseline_elapsed_ms"]),
                "codeatlas_elapsed_ms_stats": _num_stats(values["codeatlas_elapsed_ms"]),
                "baseline_tokens_stats": _num_stats(values["baseline_tokens"]),
                "codeatlas_tokens_stats": _num_stats(values["codeatlas_tokens"]),
            }
        )
    out.sort(key=lambda item: item["baseline"])
    return out


def _normalize_unavailable_reason(reason: Any) -> str:
    text = str(reason or "").strip()
    return text if text else "unavailable (reason not captured)"


def _evaluate_release_gate(
    summary: dict[str, Any],
    *,
    pairwise_baseline: str,
    pairwise_min_samples: int,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    status = str(summary.get("status", "unknown"))
    iterations = int(summary.get("iterations", 0))
    iterations_ok = int(summary.get("iterations_ok", 0))

    status_ok = status == "ok"
    checks.append(
        {
            "name": "pipeline_status_ok",
            "pass": bool(status_ok),
            "required": True,
            "detail": f"pipeline status is '{status}'",
        }
    )

    repeat_ok = iterations_ok == iterations and iterations > 0
    checks.append(
        {
            "name": "all_iterations_ok",
            "pass": bool(repeat_ok),
            "required": True,
            "detail": f"iterations_ok={iterations_ok}/{iterations}",
        }
    )

    by_baseline = summary.get("by_baseline", {})
    for baseline, values in by_baseline.items():
        unavailable = int(values.get("unavailable", 0))
        reasons = values.get("unavailable_reasons", [])
        has_reason = unavailable == 0 or any(
            _normalize_unavailable_reason(item.get("reason")) != "unavailable (reason not captured)"
            for item in reasons
        )
        checks.append(
            {
                "name": f"baseline_{baseline}_unavailable_reason",
                "pass": bool(has_reason),
                "required": True,
                "detail": f"{baseline}: unavailable={unavailable}, reasons={reasons}",
            }
        )

    pairwise_item = None
    for item in summary.get("pairwise_advantage", []):
        if str(item.get("baseline")) == str(pairwise_baseline):
            pairwise_item = item
            break

    count = int(pairwise_item.get("count", 0)) if pairwise_item else 0
    pairwise_ok = pairwise_item is not None and count >= pairwise_min_samples
    checks.append(
        {
            "name": "pairwise_sample_floor",
            "pass": bool(pairwise_ok),
            "required": True,
            "detail": (
                f"{pairwise_baseline}: samples={count}, min_required={pairwise_min_samples}, "
                f"present={pairwise_item is not None}"
            ),
        }
    )

    return {
        "enabled": True,
        "passed": all(item.get("pass") for item in checks if item.get("required")),
        "pairwise_baseline": pairwise_baseline,
        "pairwise_min_samples": pairwise_min_samples,
        "checks": checks,
    }


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("no_data\n", encoding="utf-8")
        return

    header = sorted({key for row in rows for key in row.keys()})
    lines = [",".join(header)]
    for row in rows:
        entries: list[str] = []
        for key in header:
            value = row.get(key)
            if value is None:
                value = ""
            if isinstance(value, str):
                if "," in value or "\"" in value or "\n" in value:
                    value = '"%s"' % value.replace('"', '""')
                entries.append(value)
            else:
                entries.append(str(value))
        lines.append(",".join(entries))
    path.write_text("\n".join(lines), encoding="utf-8")


def _format_cli(cmd: list[str]) -> str:
    return " ".join(shlex.quote(item) for item in cmd)


def _run_perf_probe(
    *,
    ablation_root: Path,
    queries: list[str],
    top_k: int,
    timeout: float,
    output_dir: Path,
    output_prefix: str,
    run_id: str,
) -> dict[str, Any]:
    if not queries:
        return {"status": "skipped", "reason": "no perf queries"}
    output = output_dir / f"{output_prefix}-{run_id}-perf.json"
    command = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "perf_baseline.py"),
        "--repo",
        str(ablation_root),
        "--queries",
        ",".join([item.strip() for item in queries if item.strip()]),
        "--top-k",
        str(top_k),
        "--output-json",
        str(output),
    ]
    started = time.perf_counter()
    try:
        proc = subprocess.run(
            command,
            cwd=str(PROJECT_ROOT),
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "error",
            "error": f"perf probe timeout after {timeout}s",
            "command": _format_cli(command),
        }
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    if proc.returncode != 0:
        return {
            "status": "error",
            "return_code": proc.returncode,
            "command": _format_cli(command),
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "elapsed_ms": elapsed_ms,
        }
    payload = None
    if output.exists():
        try:
            payload = json.loads(output.read_text(encoding="utf-8"))
        except Exception:
            payload = None
    return {"status": "ok", "elapsed_ms": elapsed_ms, "output": str(output), "payload": payload}


def _run_ablation_once(
    *,
    args: argparse.Namespace,
    iteration: int,
    run_id: str,
    output_file: Path,
) -> tuple[dict[str, Any], bool]:
    iteration_run_id = f"{run_id}-iter{iteration:02d}"
    start = time.perf_counter()
    started_at = _iso_now()
    try:
        payload = ab.run_ablation(
            ablation_root=Path(args.ablation_root).expanduser().resolve(),
            query_plan=Path(args.query_plan).expanduser().resolve(),
            repo_filters=args.repo or None,
            default_top_k=args.top_k,
            out_path=output_file,
            md_path=None,
            timeout=args.timeout,
            mcp_timeout=args.mcp_timeout,
            include_categories=set(args.category) if args.category else None,
        )
        status = payload.get("status", "ok") == "ok"
    except Exception as exc:
        status = False
        payload = {
            "status": "error",
            "error": str(exc),
            "summary": {
                "total_tasks": 0,
                "completed": 0,
                "schema_used": [],
                "repo_count": 0,
                "by_baseline": {},
            },
            "results": [],
        }
    payload["run_id"] = iteration_run_id
    payload["pipeline_run_id"] = run_id
    payload["pipeline"] = {
        "iteration": iteration,
        "iteration_run_id": iteration_run_id,
        "iteration_started_at": started_at,
        "iteration_finished_at": _iso_now(),
        "iteration_elapsed_ms": int((time.perf_counter() - start) * 1000),
    }
    return payload, bool(status)


def _run_pipeline_core(args: argparse.Namespace) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    run_id = args.run_id or datetime.now().strftime("%Y%m%dT%H%M%S")
    iterations = max(1, args.iterations)
    all_rows: list[dict[str, Any]] = []
    iteration_meta: list[dict[str, Any]] = []
    iteration_files: list[str] = []
    seen_baselines: set[str] = set()

    ok_count = 0
    for iteration in range(1, iterations + 1):
        iteration_run_id = f"{run_id}-iter{iteration:02d}"
        output_file = output_dir / f"{args.output_prefix}-{iteration_run_id}.json"
        payload, status_ok = _run_ablation_once(
            args=args,
            iteration=iteration,
            run_id=run_id,
            output_file=output_file,
        )
        output_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        iteration_files.append(str(output_file))

        if not status_ok:
            if args.fail_fast:
                raise RuntimeError(f"iteration {iteration_run_id} failed: {payload.get('error', 'unknown error')}")
        else:
            ok_count += 1

        if status_ok:
            all_rows.extend(_flatten_task_results(payload, iteration, iteration_run_id))
            seen_baselines.update(payload.get("summary", {}).get("by_baseline", {}).keys())
        iteration_meta.append(
            {
                "iteration": iteration,
                "iteration_run_id": iteration_run_id,
                "status": payload.get("status", "error"),
                "elapsed_ms": payload.get("pipeline", {}).get("iteration_elapsed_ms", 0),
                "output": str(output_file),
                "summary": payload.get("summary", {}),
            }
        )

    rows_csv = output_dir / f"{args.output_prefix}-{run_id}-rows.csv"
    _write_csv(rows_csv, all_rows)

    summary = {
        "iterations": iterations,
        "iterations_ok": ok_count,
        "task_signatures": len({_task_signature(row) for row in all_rows}),
        "task_rows": len(all_rows),
        "by_baseline": _aggregate_by_baseline(all_rows),
        "by_category": _aggregate_by_category(all_rows),
        "by_repo": _aggregate_by_repo(all_rows),
        "pairwise_advantage": _pairwise_advantage(all_rows, baseline_ref=args.pairwise_baseline),
        "iteration_files": iteration_meta,
        "artifacts_count": 2 + len(iteration_files) + 1,
    }
    summary["release_gate"] = _evaluate_release_gate(
        summary,
        pairwise_baseline=args.pairwise_baseline,
        pairwise_min_samples=max(args.pairwise_min_samples, 0),
    )

    payload_out = {
        "schema_version": 1,
        "pipeline_version": PIPELINE_VERSION,
        "generated_at": _iso_now(),
        "status": "ok" if ok_count == iterations else "partial",
        "run_id": run_id,
        "environment": _collect_environment(),
        "config": {
            "ablation_root": str(Path(args.ablation_root).expanduser().resolve()),
            "query_plan": str(Path(args.query_plan).expanduser().resolve()),
            "query_plan_sha256": _sha256_file(Path(args.query_plan).expanduser().resolve()),
            "repos": args.repo or [],
            "categories": args.category or [],
            "iterations": iterations,
            "top_k": args.top_k,
            "timeout": args.timeout,
            "mcp_timeout": args.mcp_timeout,
            "perf_enabled": bool(args.run_perf),
            "perf_queries": args.perf_queries,
            "perf_top_k": args.perf_top_k,
            "pairwise_baseline": args.pairwise_baseline,
            "pairwise_min_samples": max(args.pairwise_min_samples, 0),
            "require_gate": bool(args.require_gate),
        },
        "summary": summary,
        "iterations": iteration_meta,
        "artifacts": {
            "summary_json": str(output_dir / f"{args.output_prefix}-{run_id}.json"),
            "markdown": str(output_dir / f"{args.output_prefix}-{run_id}.md"),
            "rows_csv": str(rows_csv),
            "iteration_raw": iteration_files,
        },
        "baseline_presence": sorted(seen_baselines),
    }

    if args.run_perf:
        payload_out["summary"]["perf"] = _run_perf_probe(
            ablation_root=Path(args.ablation_root).expanduser().resolve(),
            queries=args.perf_queries,
            top_k=args.perf_top_k,
            timeout=args.perf_timeout,
            output_dir=output_dir,
            output_prefix=args.output_prefix,
            run_id=run_id,
        )
        perf = payload_out["summary"]["perf"]
        if isinstance(perf, dict) and perf.get("status") == "ok":
            payload_out["artifacts"]["perf_json"] = perf.get("output")

    summary_path = Path(payload_out["artifacts"]["summary_json"])
    markdown_path = Path(payload_out["artifacts"]["markdown"])
    _write_markdown(payload_out, markdown_path)
    summary_path.write_text(json.dumps(payload_out, ensure_ascii=False, indent=2), encoding="utf-8")

    return payload_out, all_rows


def _task_signature(row: dict[str, Any]) -> str:
    return f"{row.get('repo','')}|{row.get('task_id','')}|{row.get('baseline','')}|{row.get('query_top_k', '')}"


def _fmt(value: Any) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def _write_markdown(payload: dict[str, Any], path: Path) -> None:
    env = payload.get("environment", {})
    config = payload.get("config", {})
    summary = payload.get("summary", {})
    by_baseline = summary.get("by_baseline", {})
    by_category = summary.get("by_category", {})
    by_repo = summary.get("by_repo", {})
    pairwise = summary.get("pairwise_advantage", [])
    pairwise_baseline = config.get("pairwise_baseline", "rg_read")

    lines: list[str] = [
        "# CodeAtlas 评测 Pipeline 报告",
        "",
        f"- 生成时间: {payload.get('generated_at')}",
        f"- pipeline_version: {payload.get('pipeline_version')}",
        f"- run_id: {payload.get('run_id')}",
        f"- status: {payload.get('status')}",
        "",
        "## 环境信息",
        f"- project_root: `{env.get('project_root', '')}`",
        f"- git_commit: `{env.get('git_commit', '')}`",
        f"- python: `{env.get('python_version', '')}`",
        f"- platform: `{env.get('platform', '')}`",
        f"- uv: {env.get('uv_available', False)}",
        f"- rg: {env.get('rg_available', False)}",
        f"- npx: {env.get('npx_available', False)}",
        f"- mcp_sdk: {env.get('mcp_sdk_available', False)}",
        "",
        "## 任务配置",
        f"- ablation_root: `{config.get('ablation_root')}`",
        f"- query_plan: `{config.get('query_plan')}`",
        f"- query_plan_sha256: `{config.get('query_plan_sha256', '')}`",
        f"- repos: `{', '.join(config.get('repos', []))}`",
        f"- categories: `{', '.join(config.get('categories', []))}`",
        f"- iterations: `{config.get('iterations')}`",
        f"- top_k: `{config.get('top_k')}`",
        "",
        "## 覆盖规模",
        f"- 任务签名数: `{summary.get('task_signatures', 0)}`",
        f"- 任务行总数: `{summary.get('task_rows', 0)}`",
        f"- 迭代成功数: `{summary.get('iterations_ok', 0)}/{summary.get('iterations', 0)}`",
        "",
        "## 按 Baseline 汇总",
        "| baseline | tasks | success | unavailable | error | success_rate | time_p50(ms) | time_p95(ms) | tokens_p50 | precision@k | recall@k | overlap%_p50 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for baseline, item in sorted(by_baseline.items(), key=lambda kv: kv[0]):
        if item.get("unavailable", 0) > 0 and item.get("unavailable_reasons"):
            reasons = ", ".join(
                f"{reason_item.get('reason')}×{reason_item.get('count', 0)}"
                for reason_item in item.get("unavailable_reasons", [])
            )
            lines.append(f"- {baseline} unavailable 说明: {reasons}")
        lines.append(
            "| {baseline} | {tasks} | {success} | {unavailable} | {error} | {sr} | {tp50} | {tp95} | {tok} | {prec} | {rec} | {ov} |".format(
                baseline=baseline,
                tasks=item.get("tasks", 0),
                success=item.get("ok", 0),
                unavailable=item.get("unavailable", 0),
                error=item.get("error", 0),
                sr=_fmt(item.get("success_rate")),
                tp50=_fmt(item.get("elapsed_ms_stats", {}).get("p50")),
                tp95=_fmt(item.get("elapsed_ms_stats", {}).get("p95")),
                tok=_fmt(item.get("estimated_tokens_stats", {}).get("median")),
                prec=_fmt(item.get("precision_at_k_stats", {}).get("mean")),
                rec=_fmt(item.get("recall_at_k_stats", {}).get("mean")),
                ov=_fmt(item.get("top_k_overlap_pct_stats", {}).get("p50")),
            )
        )

    lines.extend(
        [
            "",
            "## 按类别汇总",
            "| category | rows | success | success_rate | time_p50(ms) | precision@k | recall@k |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for category, item in sorted(by_category.items(), key=lambda kv: kv[0]):
        lines.append(
            "| {category} | {rows} | {success} | {sr} | {tp50} | {prec} | {rec} |".format(
                category=category,
                rows=item.get("rows", 0),
                success=item.get("ok", 0),
                sr=_fmt(item.get("success_rate")),
                tp50=_fmt(item.get("elapsed_ms_stats", {}).get("p50")),
                prec=_fmt(item.get("precision_at_k_stats", {}).get("mean")),
                rec=_fmt(item.get("recall_at_k_stats", {}).get("mean")),
            )
        )

    lines.extend(
        [
            "",
            "## 按仓库汇总",
            "| repo | rows | success | success_rate | task_signatures |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for repo, item in sorted(by_repo.items(), key=lambda kv: kv[0]):
        lines.append(
            "| {repo} | {rows} | {success} | {sr} | {signature} |".format(
                repo=repo,
                rows=item.get("rows", 0),
                success=item.get("ok", 0),
                sr=_fmt(item.get("completed_rate")),
                signature=item.get("task_signatures", 0),
            )
        )

    lines.extend(
        [
            "",
            f"## 相对 {pairwise_baseline} 的优势（CodeAtlas vs baseline）",
            "| baseline | samples | rg_ms_p50 | codeatlas_ms_p50 | time_delta_ms_p50 | time_delta_pct_p50 | rg_tokens_p50 | codeatlas_tokens_p50 | token_delta_p50 | token_delta_pct_p50 |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    if pairwise:
        for item in pairwise:
            token_pct = item.get("token_delta_pct_stats", {})
            lines.append(
                "| {baseline} | {count} | {rg_t50} | {ca_t50} | {t50} | {pt50} | {rg_tok} | {ca_tok} | {tkd50} | {tkd_pct} |".format(
                    baseline=item.get("baseline"),
                    count=item.get("count", 0),
                    rg_t50=_fmt(item.get("baseline_elapsed_ms_stats", {}).get("p50")),
                    ca_t50=_fmt(item.get("codeatlas_elapsed_ms_stats", {}).get("p50")),
                    t50=_fmt(item.get("time_delta_ms_stats", {}).get("p50")),
                    pt50=_fmt(item.get("time_delta_pct_stats", {}).get("p50")),
                    rg_tok=_fmt(item.get("baseline_tokens_stats", {}).get("p50")),
                    ca_tok=_fmt(item.get("codeatlas_tokens_stats", {}).get("p50")),
                    tkd50=_fmt(item.get("token_delta_stats", {}).get("p50")),
                    tkd_pct=_fmt(token_pct.get("p50")),
                )
            )
    else:
        lines.append(
            f"| 无可比样本（{pairwise_baseline} 不可用或任务不满足） | 0 | - | - | - | - | - | - | - | - |"
        )

    lines.extend(
        [
            "",
            "## 迭代过程",
            "| iteration | status | elapsed_ms | output |",
            "| --- | --- | ---: | --- |",
        ]
    )
    for item in summary.get("iteration_files", []):
        lines.append(
            "| {iteration} | {status} | {elapsed} | {output} |".format(
                iteration=item.get("iteration"),
                status=item.get("status"),
                elapsed=item.get("elapsed_ms", 0),
                output=item.get("output"),
            )
        )

    lines.extend(
        [
            "",
            "## 产物",
            f"- summary: `{payload.get('artifacts', {}).get('summary_json')}`",
            f"- markdown: `{payload.get('artifacts', {}).get('markdown')}`",
            f"- rows_csv: `{payload.get('artifacts', {}).get('rows_csv')}`",
            f"- iter_raw: `{', '.join(payload.get('artifacts', {}).get('iteration_raw', []))}`",
        ]
    )
    gate = summary.get("release_gate")
    if gate:
        lines.extend(
            [
                "",
                "## 权威发布闸门",
                f"- status: {'PASS' if gate.get('passed') else 'FAIL'}",
                f"- pairwise_baseline: {gate.get('pairwise_baseline')}",
                f"- pairwise_min_samples: {gate.get('pairwise_min_samples')}",
            ]
        )
        for item in gate.get("checks", []):
            mark = "✅" if item.get("pass") else "❌"
            suffix = "（必检）" if item.get("required") else ""
            lines.append(f"- {mark} {item.get('name')}{suffix}: {item.get('detail')}")
    perf = summary.get("perf")
    if perf:
        lines.append(f"- perf_json: `{perf.get('output')}`")

    path.write_text("\\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run complete benchmark pipeline and produce audit artifacts.")
    parser.add_argument("--ablation-root", default=str(DEFAULT_ABLATION_ROOT))
    parser.add_argument("--query-plan", default=str(DEFAULT_QUERY_PLAN))
    parser.add_argument("--repo", action="append", help="Filter specific repositories.")
    parser.add_argument("--category", action="append", help="Filter task categories.")
    parser.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument("--mcp-timeout", type=float, default=DEFAULT_MCP_TIMEOUT)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--output-prefix", default=DEFAULT_OUTPUT_PREFIX)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--run-perf", action="store_true")
    parser.add_argument("--perf-queries", nargs="*", default=DEFAULT_PERF_QUERIES)
    parser.add_argument("--perf-top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--perf-timeout", type=float, default=DEFAULT_TIMEOUT)
    parser.add_argument(
        "--pairwise-baseline",
        default=DEFAULT_PAIRWISE_BASELINE,
        help="Reference baseline for pairwise advantage and gate checks.",
    )
    parser.add_argument(
        "--pairwise-min-samples",
        type=int,
        default=DEFAULT_PAIRWISE_MIN_SAMPLES,
        help="Minimum accepted count for pairwise advantage baseline.",
    )
    parser.add_argument("--fail-fast", action="store_true", help="Stop pipeline on first iteration failure.")
    parser.add_argument(
        "--require-gate",
        action="store_true",
        help="Run release gate checks and return non-zero on required failure.",
    )
    return parser.parse_args()


def run_pipeline(args: argparse.Namespace) -> dict[str, Any]:
    payload, _ = _run_pipeline_core(args)
    return payload


def main() -> int:
    args = parse_args()
    payload = run_pipeline(args)
    if args.require_gate:
        gate = payload.get("summary", {}).get("release_gate", {})
        if not gate.get("passed"):
            print("release_gate=failed")
            for item in gate.get("checks", []):
                if item.get("required") and not item.get("pass"):
                    print(f"  - {item.get('name')}: {item.get('detail')}")
            return 2
    print(
        "pipeline_status={status} run_id={run_id} tasks={tasks} iterations={iterations} "
        "summary={summary} rows={rows} report={report}".format(
            status=payload.get("status"),
            run_id=payload.get("run_id"),
            tasks=payload.get("summary", {}).get("task_rows", 0),
            iterations=payload.get("summary", {}).get("iterations", 0),
            summary=payload.get("artifacts", {}).get("summary_json"),
            rows=payload.get("artifacts", {}).get("rows_csv"),
            report=payload.get("artifacts", {}).get("markdown"),
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
