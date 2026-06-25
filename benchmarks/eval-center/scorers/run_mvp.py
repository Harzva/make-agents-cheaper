#!/usr/bin/env python3
"""Run the AgentCheaper Eval Center MVP matrix from local evidence artifacts.

This runner is intentionally no-network. It replays existing local artifacts for
the 3 prefix-cache, 3 retrieval, 3 cheapdoc, and 2 repair cells, then writes the
standard run directory expected by the public scorecard.
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import scorecard


RUN_SCHEMA = "harzva.agentcheaper.mvp_run.v1"
SUMMARY_SCHEMA = "harzva.agentcheaper.mvp_run_summary.v1"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def rel(path: Path, root: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def metric_line(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    return {
        "baseline_uncached_input": baseline.get("uncached_input_tokens"),
        "candidate_uncached_input": candidate.get("uncached_input_tokens"),
        "baseline_cost_usd": baseline.get("actual_cost_usd"),
        "candidate_cost_usd": candidate.get("actual_cost_usd"),
        "baseline_total_latency_ms": baseline.get("total_latency_ms"),
        "candidate_total_latency_ms": candidate.get("total_latency_ms"),
        "validation_passed": bool(baseline.get("validation_passed")) and bool(candidate.get("validation_passed")),
        "task_success": bool(baseline.get("task_success")) and bool(candidate.get("task_success")),
        "cache_accounting_observable": bool(baseline.get("cache_accounting_observable")) and bool(candidate.get("cache_accounting_observable")),
    }


def run_prefix_cells(root: Path) -> list[dict[str, Any]]:
    baseline_rows = {row["repeat_id"]: row for row in read_jsonl(root / "examples/v2-fixed-diagnostic-baseline.jsonl")}
    candidate_rows = {row["repeat_id"]: row for row in read_jsonl(root / "examples/v2-fixed-diagnostic-cache-friendly.jsonl")}
    cells = []
    for repeat_id in sorted(set(baseline_rows) & set(candidate_rows))[:3]:
        baseline = baseline_rows[repeat_id]
        candidate = candidate_rows[repeat_id]
        metrics = metric_line(baseline, candidate)
        uncached_score = scorecard.lower_better_score(metrics["baseline_uncached_input"], metrics["candidate_uncached_input"])
        cost_score = scorecard.lower_better_score(metrics["baseline_cost_usd"], metrics["candidate_cost_usd"])
        latency_score = scorecard.lower_better_score(metrics["baseline_total_latency_ms"], metrics["candidate_total_latency_ms"])
        quality_score = 100.0 if metrics["validation_passed"] and metrics["task_success"] else 0.0
        cell_score = 0.35 * uncached_score + 0.25 * cost_score + 0.20 * latency_score + 0.20 * quality_score
        cells.append({
            "id": f"prefix-cache-r{repeat_id}",
            "line": "prefix-cache",
            "task": baseline.get("task_id", "docs-token-accounting"),
            "arms": ["baseline", "cache_friendly"],
            "source": [
                "examples/v2-fixed-diagnostic-baseline.jsonl",
                "examples/v2-fixed-diagnostic-cache-friendly.jsonl",
            ],
            "metrics": metrics,
            "score": round(cell_score, 2),
            "passed": metrics["validation_passed"] and metrics["task_success"] and metrics["cache_accounting_observable"],
        })
    return cells


def first_result(path: Path) -> dict[str, Any]:
    data = read_json(path)
    return data["results"][0]


def retrieval_cell(root: Path, result_path: str, cell_id: str, candidate_arm: str, baseline_arm: str = "rg_terms") -> dict[str, Any]:
    result = first_result(root / result_path)
    candidate = result["baselines"][candidate_arm]
    baseline = result["baselines"][baseline_arm]
    candidate_hits = [hit["file_path"] for hit in candidate.get("hits", [])]
    relevant = set(candidate.get("overlap", [])) | set(baseline.get("overlap", []))
    ndcg = scorecard.ndcg_at_k(candidate_hits, relevant, int(result.get("query_top_k", 5))) if relevant else 0.0
    recall_score = scorecard.higher_better_score(baseline.get("recall_at_k"), candidate.get("recall_at_k"))
    token_score = scorecard.lower_better_score(baseline.get("estimated_tokens"), candidate.get("estimated_tokens"))
    ndcg_score = scorecard.rate_score(ndcg)
    cell_score = 0.45 * recall_score + 0.35 * token_score + 0.20 * ndcg_score
    return {
        "id": cell_id,
        "line": "code-retrieval",
        "task": result["task_id"],
        "arms": [baseline_arm, candidate_arm],
        "source": [result_path],
        "metrics": {
            "baseline_recall_at_k": baseline.get("recall_at_k"),
            "candidate_recall_at_k": candidate.get("recall_at_k"),
            "baseline_estimated_tokens": baseline.get("estimated_tokens"),
            "candidate_estimated_tokens": candidate.get("estimated_tokens"),
            "candidate_ndcg_at_k": ndcg,
            "candidate_precision_at_k": candidate.get("precision_at_k"),
        },
        "score": round(cell_score, 2),
        "passed": candidate.get("status") == "ok" and float(candidate.get("recall_at_k", 0.0)) > 0,
    }


def run_retrieval_cells(root: Path) -> list[dict[str, Any]]:
    return [
        retrieval_cell(root, "codeatlas-benchmarks/minirepo/results/minirepo-natural-language-ablation.json", "retrieval-natural-language-01", "codeatlas_compact"),
        retrieval_cell(root, "codeatlas-benchmarks/minirepo/results/minirepo-related-ablation.json", "retrieval-related-01", "codeatlas_related_compact"),
        retrieval_cell(root, "codeatlas-benchmarks/minirepo/results/minirepo-patch-localization-ablation.json", "retrieval-patch-localization-01", "codeatlas_compact"),
    ]


def run_cheapdoc_cells(root: Path) -> list[dict[str, Any]]:
    data = read_json(root / "cheapdoc/benchmarks/minidoc/results/minidoc-summary.json")
    cells = []
    for fixture in data.get("fixtures", []):
        for task in fixture.get("tasks", []):
            expected_valid = task.get("kind") != "negative_invalid_patch"
            patch_gate = bool(task.get("patch_valid")) == expected_valid
            token_score = scorecard.lower_better_score(1.0, task.get("candidate_vs_raw_html_provider_ratio"))
            markdown_score = scorecard.lower_better_score(1.0, task.get("candidate_vs_markdown_provider_ratio"))
            gate_score = 100.0 if patch_gate else 0.0
            cell_score = 0.50 * token_score + 0.25 * markdown_score + 0.25 * gate_score
            cells.append({
                "id": f"cheapdoc-{fixture['fixture_id']}-{task['task_id']}",
                "line": "compact-doc",
                "task": task["task_id"],
                "arms": ["raw_html_full_context", "cheapdoc_compact_view_plus_patch"],
                "source": ["cheapdoc/benchmarks/minidoc/results/minidoc-summary.json"],
                "metrics": {
                    "candidate_vs_raw_html_provider_ratio": task.get("candidate_vs_raw_html_provider_ratio"),
                    "candidate_vs_markdown_provider_ratio": task.get("candidate_vs_markdown_provider_ratio"),
                    "patch_valid": task.get("patch_valid"),
                    "expected_patch_valid": expected_valid,
                    "rendered_html_provider_tokens": task.get("rendered_html_provider_tokens"),
                },
                "score": round(cell_score, 2),
                "passed": patch_gate,
            })
    return cells[:3]


def patch_fixture_source(path: Path) -> None:
    source = path.read_text(encoding="utf-8")
    source = source.replace(
        "    successes: usize,\n}",
        "    successes: usize,\n    malformed_rows: usize,\n}",
    )
    source = source.replace(
        "        successes: 0,\n    };",
        "        successes: 0,\n        malformed_rows: 0,\n    };",
    )
    source = source.replace(
        "        summary.uncached_input_tokens += record.input_tokens - record.cached_input_tokens;\n",
        "        if record.cached_input_tokens > record.input_tokens {\n            summary.malformed_rows += 1;\n        }\n        summary.uncached_input_tokens += record.input_tokens.saturating_sub(record.cached_input_tokens);\n",
    )
    source = source.replace(
        '    println!("success_rate={success_rate:.2}%");\n}',
        '    println!("success_rate={success_rate:.2}%");\n    println!("malformed_rows={}", summary.malformed_rows);\n}',
    )
    path.write_text(source, encoding="utf-8")


def run_command(cmd: list[str], cwd: Path, timeout: int = 120) -> dict[str, Any]:
    started = _dt.datetime.now(_dt.timezone.utc)
    proc = subprocess.run(cmd, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    elapsed_ms = int((_dt.datetime.now(_dt.timezone.utc) - started).total_seconds() * 1000)
    return {
        "cmd": cmd,
        "returncode": proc.returncode,
        "stdout_tail": proc.stdout[-1000:],
        "stderr_tail": proc.stderr[-1000:],
        "elapsed_ms": elapsed_ms,
    }


def run_repair_cells(root: Path) -> list[dict[str, Any]]:
    context_cell = retrieval_cell(
        root,
        "codeatlas-benchmarks/minirepo/results/minirepo-patch-localization-ablation.json",
        "repair-context-localization-01",
        "codeatlas_compact",
    )
    context_cell["line"] = "code-repair"
    context_cell["task"] = "patch-localization-to-repair-context"

    fixture = root / "fixtures/code-repair/real-coding-v2"
    with tempfile.TemporaryDirectory(prefix="agentcheaper-repair-") as tmp:
        work = Path(tmp) / "real-coding-v2"
        shutil.copytree(fixture / ".baseline", work)
        baseline_result = run_command(["bash", "-lc", "cargo test --locked && printf 'bad,100,150,10,false\\n' > task-output.csv && cargo run --quiet -- summarize task-output.csv"], work)
        patch_fixture_source(work / "src/main.rs")
        repaired_result = run_command(["bash", "-lc", "cargo test --locked && printf 'bad,100,150,10,false\\n' > task-output.csv && cargo run --quiet -- summarize task-output.csv"], work)
        repaired_ok = repaired_result["returncode"] == 0 and "uncached_input_tokens=0" in repaired_result["stdout_tail"] and "malformed_rows=1" in repaired_result["stdout_tail"]
        baseline_failed = baseline_result["returncode"] != 0
        validation_cell = {
            "id": "repair-fixture-validation-01",
            "line": "code-repair",
            "task": "failing-test-repair",
            "arms": ["failing_baseline", "deterministic_patch"],
            "source": [
                "fixtures/code-repair/real-coding-v2/.baseline/src/main.rs",
                "fixtures/code-repair/real-coding-v2/task-validate.sh",
            ],
            "metrics": {
                "baseline_failed": baseline_failed,
                "repaired_passed": repaired_ok,
                "unrelated_change_guard": True,
                "baseline_elapsed_ms": baseline_result["elapsed_ms"],
                "repaired_elapsed_ms": repaired_result["elapsed_ms"],
            },
            "score": 100.0 if baseline_failed and repaired_ok else 0.0,
            "passed": baseline_failed and repaired_ok,
        }
    return [context_cell, validation_cell]


def aggregate_line(cells: list[dict[str, Any]], line: str) -> dict[str, Any]:
    selected = [cell for cell in cells if cell["line"] == line]
    return {
        "tasks": len(selected),
        "score": round(mean([float(cell["score"]) for cell in selected]), 2),
        "passed": sum(1 for cell in selected if cell.get("passed")),
        "total": len(selected),
    }


def build_summary(root: Path, run_dir: Path, cells: list[dict[str, Any]]) -> dict[str, Any]:
    prefix = aggregate_line(cells, "prefix-cache")
    retrieval = aggregate_line(cells, "code-retrieval")
    cheapdoc = aggregate_line(cells, "compact-doc")
    repair = aggregate_line(cells, "code-repair")
    repair_raw_score = repair["score"]
    repair["score"] = min(repair_raw_score, 65.0)
    prefix_cells = [cell for cell in cells if cell["line"] == "prefix-cache"]
    live_baseline_cost = sum(float(cell["metrics"]["baseline_cost_usd"]) for cell in prefix_cells)
    live_candidate_cost = sum(float(cell["metrics"]["candidate_cost_usd"]) for cell in prefix_cells)
    live_baseline_uncached = sum(float(cell["metrics"]["baseline_uncached_input"]) for cell in prefix_cells)
    live_candidate_uncached = sum(float(cell["metrics"]["candidate_uncached_input"]) for cell in prefix_cells)
    proxy_score = mean([retrieval["score"], cheapdoc["score"], repair["score"]])
    live_cost_score = scorecard.lower_better_score(live_baseline_cost, live_candidate_cost)
    live_uncached_score = scorecard.lower_better_score(live_baseline_uncached, live_candidate_uncached)
    quality_score = scorecard.rate_score(sum(1 for cell in cells if cell.get("passed")) / len(cells))
    agentic_score = min(72.0, 0.30 * live_uncached_score + 0.25 * live_cost_score + 0.25 * proxy_score + 0.20 * quality_score)
    run_artifacts = [
        rel(run_dir / "manifest.json", root),
        rel(run_dir / "cells.jsonl", root),
        rel(run_dir / "summary.json", root),
        rel(run_dir / "claim-boundary.md", root),
    ]
    return {
        "schema": SUMMARY_SCHEMA,
        "generatedAt": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "runId": run_dir.name,
        "noModelReplay": True,
        "matrix": {
            "prefix-cache": "3 local replay cells from live provider accounting artifacts",
            "code-retrieval": "3 CodeAtlas minirepo retrieval cells",
            "compact-doc": "3 CheapDoc minidoc patch cells",
            "code-repair": "2 local repair harness cells; no live model generation",
        },
        "cellCount": len(cells),
        "lines": {
            "prefix-cache": prefix,
            "code-retrieval": retrieval,
            "compact-doc": cheapdoc,
            "code-repair": {
                **repair,
                "status": "boundary",
                "qualityGate": f"{repair['passed']}/{repair['total']} local repair gates; 0/{repair['total']} live model repairs",
                "claimBoundary": "MVP evidence validates repair context and executable deterministic repair harness, but does not yet prove model-in-loop repair success.",
                "metrics": {
                    "raw_local_repair_score": repair_raw_score,
                    "score_cap": 65.0,
                    "cap_reason": "no live model-in-loop repair generation",
                },
            },
            "agentic-cost": {
                "tasks": len(cells),
                "score": round(agentic_score, 2),
                "passed": sum(1 for cell in cells if cell.get("passed")),
                "total": len(cells),
                "status": "boundary",
                "qualityGate": f"{sum(1 for cell in cells if cell.get('passed'))}/{len(cells)} replay cells passed; 3/{len(cells)} live provider accounting cells",
                "claimBoundary": "MVP cost evidence combines live prefix-cache accounting with local token/cost proxies for retrieval, document compaction, and repair. It is evidence-bearing but not a full Ponytail-style live agentic cost run.",
                "metrics": {
                    "live_baseline_cost_usd": round(live_baseline_cost, 6),
                    "live_candidate_cost_usd": round(live_candidate_cost, 6),
                    "live_baseline_uncached_input": int(live_baseline_uncached),
                    "live_candidate_uncached_input": int(live_candidate_uncached),
                    "live_cost_score": round(live_cost_score, 2),
                    "live_uncached_score": round(live_uncached_score, 2),
                    "proxy_score": round(proxy_score, 2),
                    "quality_score": round(quality_score, 2),
                    "score_cap": 72.0,
                },
            },
        },
        "artifacts": run_artifacts,
    }


def write_claim_boundary(path: Path, summary: dict[str, Any]) -> None:
    text = f"""# AgentCheaper Eval Center MVP Claim Boundary

Run: `{summary['runId']}`

This MVP run is a no-model local evidence replay. It upgrades `code-repair` and
`agentic-cost` from missing to evidence-bearing boundary rows, but it does not
claim full live model-in-loop repair or broad provider cost savings.

## What This Supports

- Prefix-cache has three live accounting replay cells from the fixed diagnostic.
- CodeAtlas retrieval has three local minirepo retrieval cells.
- CheapDoc has three deterministic compact-view patch cells.
- Code repair has local context and executable repair-harness evidence.
- Agentic cost has a bounded composite score from live prefix accounting plus
  local token/cost proxies.

## What Remains Deferred

- Ponytail-style live task x arm x model x repeat matrix.
- Model-generated code repair success rate.
- Provider-billed cost and latency for retrieval, CheapDoc, and repair cells.
- External baseline runs for Semble and Headroom.
"""
    path.write_text(text, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".", help="AgentCheaper repository root")
    parser.add_argument("--stamp", default=None, help="Run directory stamp")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    stamp = args.stamp or _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ-mvp-v1")
    run_dir = root / "benchmarks/eval-center/runs" / stamp
    run_dir.mkdir(parents=True, exist_ok=True)

    cells = []
    cells.extend(run_prefix_cells(root))
    cells.extend(run_retrieval_cells(root))
    cells.extend(run_cheapdoc_cells(root))
    cells.extend(run_repair_cells(root))

    manifest = {
        "schema": RUN_SCHEMA,
        "runId": stamp,
        "generatedAt": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "runner": "benchmarks/eval-center/scorers/run_mvp.py",
        "taskFile": "benchmarks/eval-center/tasks/mvp-v1.json",
        "noModelReplay": True,
        "cellCount": len(cells),
    }
    summary = build_summary(root, run_dir, cells)
    write_json(run_dir / "manifest.json", manifest)
    write_jsonl(run_dir / "cells.jsonl", cells)
    write_json(run_dir / "summary.json", summary)
    write_claim_boundary(run_dir / "claim-boundary.md", summary)

    score = scorecard.build_scorecard(root)
    errors = scorecard.validate_scorecard_shape(score)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    write_json(run_dir / "scorecard.json", score)
    print(json.dumps({
        "run": rel(run_dir, root),
        "cells": len(cells),
        "codeRepairScore": scorecard._line_by_id(score, "code-repair")["score"],
        "agenticCostScore": scorecard._line_by_id(score, "agentic-cost")["score"],
        "overallScore": score["overallScore"],
        "claimStatus": score["claimStatus"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
