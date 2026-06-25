#!/usr/bin/env python
"""Minimal performance baseline script for map/search latency."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _percentile(values: list[int], pct: int) -> int:
    if not values:
        return 0
    if pct <= 0:
        return int(min(values))
    if pct >= 100:
        return int(max(values))
    sorted_values = sorted(values)
    idx = int((len(sorted_values) - 1) * (pct / 100))
    return int(sorted_values[idx])


def _repo_env(repo_root: Path) -> dict[str, str]:
    env = os.environ.copy()
    src_path = str(PROJECT_ROOT / "src")
    prev = env.get("PYTHONPATH", "")
    if prev:
        env["PYTHONPATH"] = f"{src_path}{os.pathsep}{prev}"
    else:
        env["PYTHONPATH"] = src_path
    # Keep CLI execution path deterministic for make/perf parity.
    env["CODEATLAS_PYTHON"] = os.environ.get("CODEATLAS_PYTHON", sys.executable)
    return env


def _run_json_command(repo: Path, args: list[str], *, env: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
    runner = env.get("CODEATLAS_PYTHON") if env else sys.executable
    cmd = [runner, "-m", "codeatlas", *args]
    started = time.perf_counter()
    completed = subprocess.run(
        cmd,
        cwd=str(repo),
        text=True,
        env=env,
        capture_output=True,
        check=False,
    )
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed: {' '.join(cmd)}\n"
            f"stdout: {completed.stdout}\n"
            f"stderr: {completed.stderr}"
        )
    try:
        payload = json.loads(completed.stdout)
    except Exception as exc:
        raise RuntimeError(f"command output is not valid JSON: {completed.stdout[:512]}") from exc
    if payload.get("status") != "ok":
        raise RuntimeError(f"command status={payload.get('status')}: {payload.get('error', {}).get('message')}")
    payload["_command_elapsed_ms"] = elapsed_ms
    return elapsed_ms, payload


def _run_search_batch(
    repo: Path,
    queries: Iterable[str],
    *,
    top_k: int,
    content: str,
    env: dict[str, str],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    query_list = list(queries)

    def _run_single(query: str) -> dict[str, Any]:
        _, payload = _run_json_command(
            repo,
            ["search", query, ".", "--content", content, "--top-k", str(top_k), "--json"],
            env=env,
        )
        return payload

    with ThreadPoolExecutor(max_workers=min(len(query_list), 4)) as executor:
        for query, payload in zip(query_list, executor.map(_run_single, query_list)):
            result = payload.get("data", {})
            results.append(
                {
                    "query": str(result.get("query", query)),
                    "elapsed_ms": int(payload.get("elapsed_ms", 0)),
                    "result_count": int(result.get("result_count", 0)),
                }
            )
    return results


def collect_baseline(
    repo_root: Path,
    queries: list[str],
    *,
    top_k: int,
    content: str,
    clear_cache: bool = False,
) -> dict[str, Any]:
    env = _repo_env(repo_root)
    cache_path = repo_root / ".codeatlas" / "cache" / "map.json"
    if clear_cache and cache_path.exists():
        cache_path.unlink()

    _, map_payload_cold = _run_json_command(repo_root, ["map", ".", "--json"], env=env)
    search_payloads_cold = _run_search_batch(
        repo_root,
        queries,
        top_k=top_k,
        content=content,
        env=env,
    )

    # Re-run with cache present and collect warm path.
    _, map_payload_hot = _run_json_command(repo_root, ["map", ".", "--json"], env=env)
    search_payloads_hot = _run_search_batch(
        repo_root,
        queries,
        top_k=top_k,
        content=content,
        env=env,
    )

    cold_search_ms = [item["elapsed_ms"] for item in search_payloads_cold]
    hot_search_ms = [item["elapsed_ms"] for item in search_payloads_hot]

    return {
        "schema_version": 1,
        "command": "perf-baseline",
        "status": "ok",
        "elapsed_ms": int(
            map_payload_cold.get("elapsed_ms", 0)
            + map_payload_hot.get("elapsed_ms", 0)
            + sum(cold_search_ms)
            + sum(hot_search_ms)
        ),
        "data": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "repo": str(repo_root),
            "content_type": content,
            "top_k": top_k,
            "queries": queries,
            "map": {
                "cold": {
                    "status": map_payload_cold.get("status"),
                    "elapsed_ms": int(map_payload_cold.get("elapsed_ms", 0)),
                    "file_count": int(map_payload_cold.get("data", {}).get("file_count", 0)),
                    "stale": bool(map_payload_cold.get("data", {}).get("stale", False)),
                },
                "hot": {
                    "status": map_payload_hot.get("status"),
                    "elapsed_ms": int(map_payload_hot.get("elapsed_ms", 0)),
                    "file_count": int(map_payload_hot.get("data", {}).get("file_count", 0)),
                    "stale": bool(map_payload_hot.get("data", {}).get("stale", False)),
                },
            },
            "search": {
                "cold": {
                    "items": search_payloads_cold,
                    "p50_ms": int(median(cold_search_ms)) if cold_search_ms else 0,
                    "p95_ms": _percentile(cold_search_ms, 95),
                },
                "hot": {
                    "items": search_payloads_hot,
                    "p50_ms": int(median(hot_search_ms)) if hot_search_ms else 0,
                    "p95_ms": _percentile(hot_search_ms, 95),
                },
            },
            "delta": {
                "map_ms": int(map_payload_hot.get("elapsed_ms", 0) - map_payload_cold.get("elapsed_ms", 0)),
                "search_ms": int(sum(hot_search_ms) - sum(cold_search_ms)),
                "search_p50_delta_ms": int((median(hot_search_ms) if hot_search_ms else 0) - (median(cold_search_ms) if cold_search_ms else 0)),
                "search_p95_delta_ms": int(
                    _percentile(hot_search_ms, 95) - _percentile(cold_search_ms, 95)
                ),
            },
        },
    }


def write_markdown(path: Path, payload: dict[str, Any]) -> None:
    data = payload["data"]
    lines = [
        "# CodeAtlas 性能基线",
        "",
        f"- time: {data['generated_at']}",
        f"- repo: {data['repo']}",
        "",
        "## Map",
        f"- cold: {data['map']['cold']['elapsed_ms']}ms",
        f"- hot: {data['map']['hot']['elapsed_ms']}ms",
        "",
        "## Search",
        f"- content: {data['content_type']}",
        f"- top_k: {data['top_k']}",
        f"- cold median: {data['search']['cold']['p50_ms']}ms",
        f"- hot median: {data['search']['hot']['p50_ms']}ms",
        f"- cold p95: {data['search']['cold']['p95_ms']}ms",
        f"- hot p95: {data['search']['hot']['p95_ms']}ms",
        "",
        "## Delta（hot - cold）",
        f"- map: {data['delta']['map_ms']}ms",
        f"- search sum: {data['delta']['search_ms']}ms",
        f"- search p50: {data['delta']['search_p50_delta_ms']}ms",
        f"- search p95: {data['delta']['search_p95_delta_ms']}ms",
        "",
    ]
    for item in data["queries"]:
        lines.append(f"- {item}")
    path.write_text("\\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Collect map/search latency baselines for map/search commands.")
    parser.add_argument("--repo", default=".", help="Repository path (default: current dir).")
    parser.add_argument(
        "--queries",
        default="compute_score,search",
        help="Comma-separated search queries for the benchmark run.",
    )
    parser.add_argument("--top-k", type=int, default=3, help="Per-query top-k.")
    parser.add_argument("--content", default="code", help="content type for search (`code`, `docs`, `config`, `all`).")
    parser.add_argument("--output-json", default=None, help="Where to write JSON baseline output.")
    parser.add_argument("--output-md", default=None, help="Where to write Markdown summary.")
    parser.add_argument("--print-summary", action="store_true", help="Print a short summary to stdout.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    repo_root = Path(args.repo).expanduser().resolve()
    if not repo_root.exists():
        raise SystemExit(f"repo does not exist: {repo_root}")
    queries = [item.strip() for item in args.queries.split(",") if item.strip()]
    if not queries:
        raise SystemExit("--queries is empty")

    payload = collect_baseline(
        repo_root,
        queries,
        top_k=args.top_k,
        content=args.content,
        clear_cache=True,
    )

    if args.output_json:
        Path(args.output_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.output_md:
        write_markdown(Path(args.output_md), payload)

    if args.print_summary:
        data = payload["data"]
        print(
            "performance-baseline: "
            f"map(cold={data['map']['cold']['elapsed_ms']}ms, hot={data['map']['hot']['elapsed_ms']}ms) "
            f"search_p50(cold={data['search']['cold']['p50_ms']}ms, hot={data['search']['hot']['p50_ms']}ms)"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
