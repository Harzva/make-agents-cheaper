"""Smoke test for full evaluation pipeline output artifacts."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"


def _run_pipeline(repo_root: Path, query_plan: Path, out_dir: Path, extra_args: list[str] | None = None) -> Path:
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{SRC_ROOT}"

    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "eval_pipeline.py"),
        "--ablation-root",
        str(repo_root),
        "--query-plan",
        str(query_plan),
        "--repo",
        "repo-a",
        "--iterations",
        "1",
        "--top-k",
        "3",
        "--timeout",
        "20",
        "--mcp-timeout",
        "10",
        "--output-dir",
        str(out_dir),
        "--output-prefix",
        "pipeline-smoke",
    ]
    if extra_args:
        cmd.extend(extra_args)

    result = subprocess.run(cmd, text=True, capture_output=True, env=env, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"eval_pipeline failed: {result.returncode}: {result.stdout}\n{result.stderr}")

    summary_match = re.search(r"summary=([^\s]+)", result.stdout)
    report_match = re.search(r"report=([^\s]+)", result.stdout)
    if summary_match:
        return Path(summary_match.group(1))
    if report_match:
        return Path(report_match.group(1)).with_suffix(".json")
    raise RuntimeError(f"cannot parse pipeline artifact path: {result.stdout}")


def test_eval_pipeline_smoke() -> None:
    with TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        ablation_root = workdir / "ablation"
        repo_root = ablation_root / "repo-a"
        repo_root.mkdir(parents=True)

        (repo_root / "main.py").write_text("def hello():\n    return \"hello\"\n")
        (repo_root / "README.md").write_text("pipeline smoke repo\n")

        query_plan = workdir / "ablation_queries.json"
        query_plan.write_text(
            json.dumps(
                {
                    "repos": [
                        {
                            "repo": "repo-a",
                            "tasks": [
                                {
                                    "id": "smoke-1",
                                    "category": "codemap",
                                    "query": "hello\n",
                                    "top_k": 3,
                                    "expected_patterns": ["main.py"],
                                    "baseline_preference": ["codeatlas", "rg_read"],
                                    "codeatlas_content_types": ["code", "docs"],
                                }
                            ],
                        }
                    ]
                }
            )
        )

        out_dir = workdir / "reports"
        out_dir.mkdir()

        summary_path = _run_pipeline(repo_root=ablation_root, query_plan=query_plan, out_dir=out_dir)
        assert summary_path.exists()

        payload = json.loads(summary_path.read_text(encoding="utf-8"))
        assert payload["status"] == "ok"
        summary = payload["summary"]
        assert summary["iterations"] == 1
        assert summary["iterations_ok"] == 1
        assert summary["task_rows"] >= 2  # includes codeatlas + rg_read baselines
        pairwise = summary.get("pairwise_advantage", [])
        assert any(item.get("baseline") == "rg_read" for item in pairwise)

        artifacts = payload["artifacts"]
        assert Path(artifacts["summary_json"]).exists()
        assert Path(artifacts["markdown"]).exists()
        assert Path(artifacts["rows_csv"]).exists()

        rows_csv = Path(artifacts["rows_csv"]).read_text(encoding="utf-8")
        assert "repo" in rows_csv

        # release gate metadata should be present and include required checks.
        gate = summary.get("release_gate", {})
        assert gate.get("enabled") is True
        assert gate.get("pairwise_baseline") == "rg_read"
        assert isinstance(gate.get("checks"), list)


def test_eval_pipeline_gate_records_threshold() -> None:
    with TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        ablation_root = workdir / "ablation"
        repo_root = ablation_root / "repo-a"
        repo_root.mkdir(parents=True)

        (repo_root / "main.py").write_text("def hello():\n    return \"hello\"\n")
        (repo_root / "README.md").write_text("pipeline smoke repo\n")

        query_plan = workdir / "ablation_queries.json"
        query_plan.write_text(
            json.dumps(
                {
                    "repos": [
                        {
                            "repo": "repo-a",
                            "tasks": [
                                {
                                    "id": "smoke-1",
                                    "category": "codemap",
                                    "query": "hello\n",
                                    "top_k": 3,
                                    "expected_patterns": ["main.py"],
                                    "baseline_preference": ["codeatlas", "rg_read"],
                                    "codeatlas_content_types": ["code", "docs"],
                                }
                            ],
                        }
                    ]
                }
            )
        )

        out_dir = workdir / "reports"
        out_dir.mkdir()

        summary_path = _run_pipeline(
            repo_root=ablation_root,
            query_plan=query_plan,
            out_dir=out_dir,
            extra_args=["--pairwise-baseline", "rg_read", "--pairwise-min-samples", "1"],
        )
        payload = json.loads(summary_path.read_text(encoding="utf-8"))
        gate = payload["summary"]["release_gate"]
        assert gate.get("pairwise_baseline") == "rg_read"
        assert gate.get("pairwise_min_samples") == 1


def test_eval_pipeline_require_gate_enforced() -> None:
    with TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        ablation_root = workdir / "ablation"
        repo_root = ablation_root / "repo-a"
        repo_root.mkdir(parents=True)

        (repo_root / "main.py").write_text("def hello():\n    return \"hello\"\n")
        (repo_root / "README.md").write_text("pipeline smoke repo\n")

        query_plan = workdir / "ablation_queries.json"
        query_plan.write_text(
            json.dumps(
                {
                    "repos": [
                        {
                            "repo": "repo-a",
                            "tasks": [
                                {
                                    "id": "smoke-1",
                                    "category": "codemap",
                                    "query": "hello\n",
                                    "top_k": 3,
                                    "expected_patterns": ["main.py"],
                                    "baseline_preference": ["codeatlas", "rg_read"],
                                    "codeatlas_content_types": ["code", "docs"],
                                }
                            ],
                        }
                    ]
                }
            )
        )

        out_dir = workdir / "reports"
        out_dir.mkdir()

        env = os.environ.copy()
        env["PYTHONPATH"] = f"{SRC_ROOT}"
        cmd = [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "eval_pipeline.py"),
            "--ablation-root",
            str(ablation_root),
            "--query-plan",
            str(query_plan),
            "--repo",
            "repo-a",
            "--iterations",
            "1",
            "--top-k",
            "3",
            "--timeout",
            "20",
            "--mcp-timeout",
            "10",
            "--output-dir",
            str(out_dir),
            "--output-prefix",
            "pipeline-gate-fail",
            "--require-gate",
            "--pairwise-baseline",
            "__not_exist__",
            "--pairwise-min-samples",
            "1",
        ]
        result = subprocess.run(cmd, text=True, capture_output=True, env=env, check=False)
        assert result.returncode == 2
        assert "release_gate=failed" in result.stdout
