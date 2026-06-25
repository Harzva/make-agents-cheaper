#!/usr/bin/env python3
"""No-model selftests for AgentCheaper Eval Center scorers."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import scorecard


def assert_close(name: str, actual: float, expected: float, eps: float = 1e-6) -> None:
    if abs(actual - expected) > eps:
        raise AssertionError(f"{name}: expected {expected}, got {actual}")


def test_prefix_metric_direction() -> None:
    assert_close("2x lower is max score", scorecard.lower_better_score(100, 50), 100.0)
    assert_close("parity is 50", scorecard.lower_better_score(100, 100), 50.0)
    assert_close("regression is below 50", scorecard.lower_better_score(50, 100), 25.0)


def test_retrieval_metrics() -> None:
    ranked = ["a", "b", "c", "d"]
    relevant = {"b", "d"}
    assert_close("recall@1", scorecard.recall_at_k(ranked, relevant, 1), 0.0)
    assert_close("recall@2", scorecard.recall_at_k(ranked, relevant, 2), 0.5)
    assert_close("recall@4", scorecard.recall_at_k(ranked, relevant, 4), 1.0)
    expected = (1 / 1.5849625007211563 + 1 / 2.321928094887362) / (1 + 1 / 1.5849625007211563)
    assert_close("ndcg@4", scorecard.ndcg_at_k(ranked, relevant, 4), expected)


def test_patch_gate() -> None:
    valid = {"op": "replace", "block_id": "b-01", "text": "new"}
    invalid = {"op": "replace", "text": "new"}
    malformed = {"op": "rewrite_everything", "block_id": "b-01"}
    if not scorecard.validate_patch_gate(valid):
        raise AssertionError("valid patch rejected")
    if scorecard.validate_patch_gate(invalid):
        raise AssertionError("patch without block_id accepted")
    if scorecard.validate_patch_gate(malformed):
        raise AssertionError("unknown patch op accepted")


def test_score_caps() -> None:
    if scorecard.cap_for_gates({"validation_passed": False}) != 40.0:
        raise AssertionError("validation cap failed")
    if scorecard.cap_for_gates({"safe": False, "validation_passed": False}) != 30.0:
        raise AssertionError("safety cap should dominate validation cap")
    capped = scorecard.apply_cap(91.0, scorecard.cap_for_gates({"patch_valid": False}))
    assert_close("patch cap", capped, 50.0)


def test_scorecard_generation_shape() -> None:
    root = Path(__file__).resolve().parents[3]
    payload = scorecard.build_scorecard(root)
    errors = scorecard.validate_scorecard_shape(payload)
    if errors:
        raise AssertionError("; ".join(errors))
    expected_lines = {"prefix-cache", "codeatlas-retrieval", "code-repair", "cheapdoc", "agentic-cost"}
    found = {line["id"] for line in payload["lines"]}
    if found != expected_lines:
        raise AssertionError(f"unexpected scorecard lines: {sorted(found)}")
    if payload["overallScore"] <= 0:
        raise AssertionError("overall score should reflect existing evidence")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "scorecard.json"
        scorecard.write_json(out, payload)
        loaded = json.loads(out.read_text(encoding="utf-8"))
        if loaded["schema"] != scorecard.SCORECARD_SCHEMA:
            raise AssertionError("roundtrip schema mismatch")


def test_mvp_summary_line_override() -> None:
    summary = {
        "schema": "harzva.agentcheaper.mvp_run_summary.v1",
        "runId": "selftest",
        "noModelReplay": True,
        "artifacts": ["benchmarks/eval-center/runs/selftest/summary.json"],
        "lines": {
            "code-repair": {
                "tasks": 2,
                "score": 61.5,
                "status": "boundary",
                "qualityGate": "2/2 local gates; 0/2 live model repairs",
                "claimBoundary": "selftest boundary",
            }
        },
    }
    line = scorecard._mvp_line(summary, "code-repair", "Code Repair", "local_repair_harness_score", "baseline", "candidate")
    if line is None:
        raise AssertionError("MVP line was not built")
    if line["score"] != 61.5:
        raise AssertionError("MVP line score not preserved")
    if line["status"] != "boundary":
        raise AssertionError("MVP line status not preserved")
    if not line["gates"]["evidence_present"]:
        raise AssertionError("MVP line evidence gate missing")


def test_live_repair_line_override() -> None:
    summary = {
        "schema": "harzva.agentcheaper.live_repair_matrix_summary.v1",
        "runId": "selftest-live",
        "cellCount": 4,
        "passed": 4,
        "providerCostObservable": 4,
        "unrelatedGuardPassed": 4,
        "score": 86.0,
        "status": "supported_narrowly",
        "qualityGate": "4/4 live repair cells passed",
        "metrics": {"total_provider_billed_cost_usd": 0.1},
        "artifacts": ["benchmarks/eval-center/runs/selftest-live/summary.json"],
        "claimBoundary": "selftest live boundary",
    }
    line = scorecard._live_repair_line(summary)
    if line["score"] != 86.0:
        raise AssertionError("live repair score not preserved")
    if line["status"] != "supported_narrowly":
        raise AssertionError("live repair status not preserved")
    if not line["gates"]["live_model_complete"]:
        raise AssertionError("live model gate missing")
    if line["tasks"] != 4:
        raise AssertionError("live repair cell count not propagated")


def main() -> int:
    tests = [
        test_prefix_metric_direction,
        test_retrieval_metrics,
        test_patch_gate,
        test_score_caps,
        test_scorecard_generation_shape,
        test_mvp_summary_line_override,
        test_live_repair_line_override
    ]
    for test in tests:
        test()
        print(f"ok {test.__name__}")
    print(f"selftest: {len(tests)} passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
