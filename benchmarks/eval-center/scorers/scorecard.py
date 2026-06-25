#!/usr/bin/env python3
"""Build the first AgentCheaper Eval Center scorecard from existing evidence.

This script is intentionally no-model and no-network. It reads safe summary
artifacts that already exist in the repo and emits a public scorecard for Atlas.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import math
from pathlib import Path
from typing import Any


SCORECARD_SCHEMA = "harzva.agentcheaper.scorecard.v1"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return min(max(value, low), high)


def lower_better_score(baseline: float | int | None, candidate: float | int | None) -> float:
    """Return a 0..100 score where 50 means parity and 100 means >=2x better."""
    if baseline is None or candidate is None:
        return 0.0
    baseline = float(baseline)
    candidate = float(candidate)
    if baseline <= 0 or candidate < 0:
        return 0.0
    if candidate == 0:
        return 100.0
    return clamp(50.0 * min(max(baseline / candidate, 0.0), 2.0))


def higher_better_score(baseline: float | int | None, candidate: float | int | None) -> float:
    """Return a 0..100 score where matching/exceeding baseline reaches 100."""
    if baseline is None or candidate is None:
        return 0.0
    baseline = float(baseline)
    candidate = float(candidate)
    if baseline <= 0:
        return 100.0 if candidate > 0 else 0.0
    return clamp(100.0 * candidate / baseline)


def rate_score(rate: float | int | None) -> float:
    if rate is None:
        return 0.0
    return clamp(100.0 * float(rate))


def apply_cap(score: float, cap: float | None) -> float:
    return min(score, cap) if cap is not None else score


def dcg(relevances: list[int]) -> float:
    return sum(rel / math.log2(i + 2) for i, rel in enumerate(relevances))


def ndcg_at_k(ranked_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids:
        return 0.0
    relevances = [1 if item in relevant_ids else 0 for item in ranked_ids[:k]]
    ideal = dcg([1] * min(k, len(relevant_ids)))
    return dcg(relevances) / ideal if ideal else 0.0


def recall_at_k(ranked_ids: list[str], relevant_ids: set[str], k: int) -> float:
    if not relevant_ids:
        return 0.0
    return len(set(ranked_ids[:k]) & relevant_ids) / len(relevant_ids)


def cap_for_gates(gates: dict[str, bool]) -> float | None:
    caps: list[float] = []
    if gates.get("validation_passed") is False:
        caps.append(40.0)
    if gates.get("task_success") is False:
        caps.append(40.0)
    if gates.get("safe") is False:
        caps.append(30.0)
    if gates.get("patch_valid") is False:
        caps.append(50.0)
    if gates.get("render_preserved") is False:
        caps.append(60.0)
    return min(caps) if caps else None


def validate_patch_gate(patch: dict[str, Any]) -> bool:
    return bool(patch.get("block_id")) and patch.get("op") in {"replace", "insert_after", "delete"}


def _dashboard_line(dashboard: dict[str, Any], evidence_line: str) -> dict[str, Any]:
    for line in dashboard.get("evidence_lines", []):
        if line.get("evidence_line") == evidence_line:
            return line
    return {}


def _prefix_line(dashboard: dict[str, Any], boundary: dict[str, Any]) -> dict[str, Any]:
    line = _dashboard_line(dashboard, "prefix-cache")
    metrics = boundary.get("metrics", {})
    uncached_score = lower_better_score(metrics.get("baseline_uncached_input"), metrics.get("candidate_uncached_input"))
    cost_score = lower_better_score(metrics.get("baseline_cost_usd"), metrics.get("candidate_cost_usd"))
    latency_score = lower_better_score(metrics.get("baseline_total_latency_ms"), metrics.get("candidate_total_latency_ms"))
    quality_score = 100.0 if metrics.get("validation_gate") == "3/3 vs 3/3" and metrics.get("task_success_gate") == "3/3 vs 3/3" else 0.0
    stability_score = 100.0 if metrics.get("baseline_turns") == metrics.get("candidate_turns") else 50.0
    score = 0.30 * uncached_score + 0.20 * cost_score + 0.20 * latency_score + 0.20 * quality_score + 0.10 * stability_score
    if not metrics.get("cache_accounting_observable"):
        score = min(score, 50.0)
    return {
        "id": "prefix-cache",
        "name": "Prefix Cache",
        "score": round(score, 2),
        "status": "supported_narrowly",
        "tasks": 3,
        "qualityGate": metrics.get("validation_gate", line.get("validation_gate", "unknown")),
        "primaryMetric": "uncached_input_ratio",
        "baseline": metrics.get("baseline_uncached_input"),
        "candidate": metrics.get("candidate_uncached_input"),
        "artifacts": boundary.get("evidence_artifacts", line.get("artifact_paths", [])),
        "claimBoundary": boundary.get("summary", {}).get("interpretation") or line.get("claim_boundary", ""),
        "metrics": {
            "uncached_ratio": metrics.get("uncached_ratio"),
            "cost_ratio": metrics.get("cost_ratio"),
            "total_latency_ratio": metrics.get("total_latency_ratio"),
            "cache_hit_pct_baseline": metrics.get("baseline_cache_hit_pct"),
            "cache_hit_pct_candidate": metrics.get("candidate_cache_hit_pct")
        },
        "gates": {
            "cache_accounting_observable": bool(metrics.get("cache_accounting_observable")),
            "validation_passed": metrics.get("validation_gate"),
            "task_success": metrics.get("task_success_gate")
        }
    }


def _codeatlas_line(dashboard: dict[str, Any], boundary: dict[str, Any]) -> dict[str, Any]:
    line = _dashboard_line(dashboard, "codeatlas-retrieval")
    metrics = boundary.get("metrics", {})
    related = metrics.get("find_related", {})
    patch = metrics.get("patch_localization", {})
    nl = metrics.get("natural_language", {})
    exact_quality = (
        higher_better_score(metrics.get("exact_rg_recall"), metrics.get("exact_codeatlas_recall")) +
        lower_better_score(metrics.get("exact_rg_tokens"), metrics.get("exact_codeatlas_compact_tokens"))
    ) / 2.0
    nl_quality = (
        higher_better_score(nl.get("rg_terms_mean_recall_at_k"), nl.get("codeatlas_compact_mean_recall_at_k")) +
        lower_better_score(nl.get("rg_terms_mean_estimated_tokens"), nl.get("codeatlas_compact_mean_estimated_tokens"))
    ) / 2.0
    related_quality = (
        higher_better_score(related.get("rg_terms_mean_recall_at_k"), related.get("codeatlas_related_compact_mean_recall_at_k")) +
        higher_better_score(related.get("rg_terms_mean_precision_at_k"), related.get("codeatlas_related_compact_mean_precision_at_k")) +
        lower_better_score(related.get("rg_terms_mean_estimated_tokens"), related.get("codeatlas_related_compact_mean_estimated_tokens"))
    ) / 3.0
    patch_quality = (
        higher_better_score(patch.get("rg_terms_mean_recall_at_k"), patch.get("codeatlas_compact_mean_recall_at_k")) +
        lower_better_score(patch.get("rg_terms_mean_estimated_tokens"), patch.get("codeatlas_compact_mean_estimated_tokens"))
    ) / 2.0
    score = 0.20 * exact_quality + 0.25 * nl_quality + 0.30 * related_quality + 0.25 * patch_quality
    if boundary.get("model_in_loop_repair_status") == "missing":
        score = min(score, 65.0)
    return {
        "id": "codeatlas-retrieval",
        "name": "CodeAtlas Retrieval",
        "score": round(score, 2),
        "status": "boundary",
        "tasks": int(metrics.get("exact_tasks", line.get("tasks", 0))) + int(nl.get("tasks", 0)) + int(related.get("tasks", 0)) + int(patch.get("tasks", 0)),
        "qualityGate": metrics.get("quality_gate", line.get("quality_gate", "unknown")),
        "primaryMetric": "retrieval_quality_and_token_boundary",
        "baseline": "rg_terms / rg_read",
        "candidate": "codeatlas_compact / codeatlas_related_compact",
        "artifacts": boundary.get("evidence_artifacts", line.get("artifact_paths", [])),
        "claimBoundary": boundary.get("summary", {}).get("interpretation") or metrics.get("claim_boundary", ""),
        "metrics": {
            "exact_recall_codeatlas_vs_rg": [metrics.get("exact_codeatlas_recall"), metrics.get("exact_rg_recall")],
            "natural_language_recall_codeatlas_vs_rg_terms": [nl.get("codeatlas_compact_mean_recall_at_k"), nl.get("rg_terms_mean_recall_at_k")],
            "find_related_recall_codeatlas_vs_rg_terms": [related.get("codeatlas_related_compact_mean_recall_at_k"), related.get("rg_terms_mean_recall_at_k")],
            "patch_recall_codeatlas_vs_rg_terms": [patch.get("codeatlas_compact_mean_recall_at_k"), patch.get("rg_terms_mean_recall_at_k")]
        },
        "gates": {
            "retrieval_quality_positive_claim_allowed": bool(boundary.get("summary", {}).get("retrieval_quality_positive_claim_allowed")),
            "cost_latency_positive_claim_allowed": bool(boundary.get("summary", {}).get("cost_latency_positive_claim_allowed")),
            "model_in_loop_repair_complete": bool(boundary.get("summary", {}).get("model_in_loop_repair_complete"))
        }
    }


def _cheapdoc_line(dashboard: dict[str, Any], boundary: dict[str, Any]) -> dict[str, Any]:
    line = _dashboard_line(dashboard, "cheapdoc")
    metrics = boundary.get("metrics", {})
    token_score = lower_better_score(1.0, metrics.get("mean_candidate_vs_raw_html_provider_ratio") or metrics.get("mean_candidate_vs_raw_html_ratio"))
    markdown_score = lower_better_score(1.0, metrics.get("mean_candidate_vs_markdown_provider_ratio") or metrics.get("mean_candidate_vs_markdown_ratio"))
    patch_score = rate_score(metrics.get("patch_validity"))
    score = 0.45 * token_score + 0.20 * markdown_score + 0.25 * patch_score + 0.10 * 100.0
    if metrics.get("model_loop_evidence_level") == "sanity_only_not_model_evidence":
        score = min(score, 78.0)
    return {
        "id": "cheapdoc",
        "name": "CheapDoc Compact Artifact",
        "score": round(score, 2),
        "status": "supported_narrowly",
        "tasks": int(metrics.get("tasks", line.get("tasks", 0))),
        "qualityGate": metrics.get("quality_gate", line.get("quality_gate", "unknown")),
        "primaryMetric": "candidate_vs_raw_html_provider_ratio",
        "baseline": 1.0,
        "candidate": metrics.get("mean_candidate_vs_raw_html_provider_ratio") or metrics.get("mean_candidate_vs_raw_html_ratio"),
        "artifacts": boundary.get("evidence_artifacts", line.get("artifact_paths", [])),
        "claimBoundary": boundary.get("summary", {}).get("interpretation") or line.get("claim_boundary", ""),
        "metrics": {
            "patch_validity": metrics.get("patch_validity"),
            "candidate_vs_raw_html_provider_ratio": metrics.get("mean_candidate_vs_raw_html_provider_ratio"),
            "candidate_vs_markdown_provider_ratio": metrics.get("mean_candidate_vs_markdown_provider_ratio"),
            "model_loop_evidence_level": metrics.get("model_loop_evidence_level")
        },
        "gates": {
            "external_provider_model_loop_complete": bool(boundary.get("summary", {}).get("external_provider_model_loop_complete")),
            "edit_quality_claim_allowed": bool(boundary.get("summary", {}).get("edit_quality_claim_allowed"))
        }
    }


def _missing_line(line_id: str, name: str, claim_boundary: str) -> dict[str, Any]:
    return {
        "id": line_id,
        "name": name,
        "score": 0.0,
        "status": "missing",
        "tasks": 0,
        "qualityGate": "0/0",
        "primaryMetric": "missing",
        "baseline": None,
        "candidate": None,
        "artifacts": [],
        "claimBoundary": claim_boundary,
        "metrics": {},
        "gates": {}
    }


def _line_by_id(scorecard: dict[str, Any], line_id: str) -> dict[str, Any]:
    for line in scorecard.get("lines", []):
        if line.get("id") == line_id:
            return line
    raise KeyError(line_id)


def _latest_mvp_summary(root: Path) -> dict[str, Any] | None:
    runs_dir = root / "benchmarks/eval-center/runs"
    if not runs_dir.exists():
        return None
    summaries = sorted(runs_dir.glob("*/summary.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    for path in summaries:
        try:
            summary = read_json(path)
        except json.JSONDecodeError:
            continue
        if summary.get("schema") == "harzva.agentcheaper.mvp_run_summary.v1":
            summary["_summary_path"] = path.relative_to(root).as_posix()
            return summary
    return None


def _latest_live_repair_summary(root: Path) -> dict[str, Any] | None:
    runs_dir = root / "benchmarks/eval-center/runs"
    if not runs_dir.exists():
        return None
    summaries = sorted(runs_dir.glob("*/summary.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    for path in summaries:
        try:
            summary = read_json(path)
        except json.JSONDecodeError:
            continue
        if summary.get("schema") == "harzva.agentcheaper.live_repair_matrix_summary.v1" and summary.get("status") != "blocked":
            summary["_summary_path"] = path.relative_to(root).as_posix()
            return summary
    return None


def _mvp_line(summary: dict[str, Any], line_id: str, name: str, primary_metric: str, baseline: Any, candidate: Any) -> dict[str, Any] | None:
    line = summary.get("lines", {}).get(line_id)
    if not line:
        return None
    artifacts = list(summary.get("artifacts", []))
    if summary.get("_summary_path") and summary["_summary_path"] not in artifacts:
        artifacts.append(summary["_summary_path"])
    return {
        "id": line_id,
        "name": name,
        "score": round(float(line.get("score", 0.0)), 2),
        "status": line.get("status", "boundary"),
        "tasks": int(line.get("tasks", 0)),
        "qualityGate": line.get("qualityGate", f"{line.get('passed', 0)}/{line.get('total', 0)}"),
        "primaryMetric": primary_metric,
        "baseline": baseline,
        "candidate": candidate,
        "artifacts": artifacts,
        "claimBoundary": line.get("claimBoundary", "MVP replay evidence is present, but broad live model claims remain deferred."),
        "metrics": line.get("metrics", {
            "passed": line.get("passed"),
            "total": line.get("total"),
            "no_model_replay": bool(summary.get("noModelReplay")),
            "run_id": summary.get("runId")
        }),
        "gates": {
            "evidence_present": True,
            "no_model_replay": bool(summary.get("noModelReplay")),
            "live_model_complete": False,
            "passed": line.get("passed"),
            "total": line.get("total")
        }
    }


def _live_repair_line(summary: dict[str, Any]) -> dict[str, Any]:
    artifacts = list(summary.get("artifacts", []))
    if summary.get("_summary_path") and summary["_summary_path"] not in artifacts:
        artifacts.append(summary["_summary_path"])
    return {
        "id": "code-repair",
        "name": "Code Repair",
        "score": round(float(summary.get("score", 0.0)), 2),
        "status": summary.get("status", "boundary"),
        "tasks": int(summary.get("cellCount", 0)),
        "qualityGate": summary.get("qualityGate", "unknown"),
        "primaryMetric": "live_repair_test_pass_and_cost",
        "baseline": "full_context",
        "candidate": "codeatlas_context",
        "artifacts": artifacts,
        "claimBoundary": summary.get("claimBoundary", "Live repair evidence exists, but broad repair claims remain bounded."),
        "metrics": summary.get("metrics", {}),
        "gates": {
            "live_model_complete": True,
            "provider_cost_observable": summary.get("providerCostObservable"),
            "passed": summary.get("passed"),
            "total": summary.get("cellCount"),
            "unrelated_change_guard_passed": summary.get("unrelatedGuardPassed")
        }
    }


def _claim_status(lines: list[dict[str, Any]]) -> str:
    statuses = {line["status"] for line in lines}
    if "negative" in statuses:
        return "negative"
    if "boundary" in statuses:
        return "boundary"
    if "missing" in statuses:
        return "mixed"
    if statuses == {"supported_narrowly"}:
        return "supported_narrowly"
    if statuses == {"supported"}:
        return "supported"
    return "mixed"


def build_scorecard(root: Path) -> dict[str, Any]:
    dashboard = read_json(root / "roadmap/analysis/evidence-dashboard.json")
    prefix = read_json(root / "roadmap/analysis/prefix-cache-claim-boundary.json")
    codeatlas = read_json(root / "roadmap/analysis/codeatlas-claim-boundary.json")
    cheapdoc = read_json(root / "roadmap/analysis/cheapdoc-claim-boundary.json")
    related_work = read_json(root / "benchmarks/eval-center/related-work.json")
    live_repair_summary = _latest_live_repair_summary(root)
    mvp_summary = _latest_mvp_summary(root)
    repair_line = (
        _live_repair_line(live_repair_summary)
        if live_repair_summary else
        _mvp_line(mvp_summary, "code-repair", "Code Repair", "local_repair_harness_score", "failing baseline", "deterministic patch + CodeAtlas context")
        if mvp_summary else None
    )
    agentic_cost_line = (
        _mvp_line(mvp_summary, "agentic-cost", "Agentic Cost", "mvp_cost_proxy_score", "baseline/full context/raw artifact arms", "cache-friendly/compact/local harness arms")
        if mvp_summary else None
    )

    lines = [
        _prefix_line(dashboard, prefix),
        _codeatlas_line(dashboard, codeatlas),
        repair_line or _missing_line("code-repair", "Code Repair", "Model-in-loop repair evidence is required before CodeAtlas can claim end-to-end agent repair benefit."),
        _cheapdoc_line(dashboard, cheapdoc),
        agentic_cost_line or _missing_line("agentic-cost", "Agentic Cost", "Ponytail-style live agentic cost matrix is planned but not yet run.")
    ]
    weights = {
        "prefix-cache": 0.30,
        "codeatlas-retrieval": 0.25,
        "code-repair": 0.20,
        "cheapdoc": 0.15,
        "agentic-cost": 0.10
    }
    overall = sum(weights.get(line["id"], 0.0) * line["score"] for line in lines)
    related = [
        {
            "id": source["id"],
            "role": ", ".join(source.get("agentcheaperUse", [])[:2]) or source.get("category", ""),
            "source": source["repo"],
            "localPath": source.get("localPath"),
            "observedRevision": source.get("observedRevision")
        }
        for source in related_work.get("sources", [])
    ]
    return {
        "schema": SCORECARD_SCHEMA,
        "generatedAt": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "project": "AgentCheaper",
        "benchmark": "AgentCheaper Eval Center v1",
        "overallScore": round(overall, 2),
        "claimStatus": _claim_status(lines),
        "paper": {
            "pdf": "paper/main.pdf",
            "claimCompliance": "roadmap/paper/paper-claim-compliance.json"
        },
        "lines": lines,
        "relatedWork": related
    }


def validate_scorecard_shape(scorecard: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = {"schema", "generatedAt", "project", "benchmark", "overallScore", "claimStatus", "paper", "lines", "relatedWork"}
    missing = required - set(scorecard)
    if missing:
        errors.append(f"missing top-level keys: {sorted(missing)}")
    if scorecard.get("schema") != SCORECARD_SCHEMA:
        errors.append("schema mismatch")
    if not (0 <= float(scorecard.get("overallScore", -1)) <= 100):
        errors.append("overallScore outside 0..100")
    for line in scorecard.get("lines", []):
        for key in ("id", "name", "score", "status", "tasks", "qualityGate", "primaryMetric", "artifacts", "claimBoundary", "metrics", "gates"):
            if key not in line:
                errors.append(f"line {line.get('id', '?')} missing {key}")
        if not (0 <= float(line.get("score", -1)) <= 100):
            errors.append(f"line {line.get('id', '?')} score outside 0..100")
        for artifact in line.get("artifacts", []):
            if artifact.startswith("/") or ".." in Path(artifact).parts:
                errors.append(f"line {line.get('id', '?')} has unsafe artifact path: {artifact}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".", help="AgentCheaper repository root")
    parser.add_argument("--out", default="docs/release/agentcheaper-scorecard.json", help="Output scorecard path")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    scorecard = build_scorecard(root)
    errors = validate_scorecard_shape(scorecard)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    out = Path(args.out)
    if not out.is_absolute():
        out = root / out
    write_json(out, scorecard)
    print(json.dumps({"out": str(out), "overallScore": scorecard["overallScore"], "claimStatus": scorecard["claimStatus"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
