"""Smoke checks for Rust PoC (`codeatlas-rs`) map/search parity."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import pytest


@pytest.mark.skipif(shutil.which("cargo") is None, reason="Cargo not available in current environment")
def test_rust_poc_map_search_json_contract() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    rust_root = repo_root / "codeatlas-rs"
    if not rust_root.exists():
        pytest.skip("Rust PoC crate not found")

    with TemporaryDirectory() as tmp:
        repo = Path(tmp)
        (repo / "src").mkdir()
        (repo / "src" / "main.py").write_text("def compute_score(v):\n    return v * 2\n")
        (repo / "notes.md").write_text("codeatlas rust poc smoke\n")
        (repo / "config.yml").write_text("feature: enabled\n")

        def run_cargo(args: list[str]) -> str:
            env = os.environ.copy()
            env["CARGO_TERM_COLOR"] = "never"
            result = subprocess.run(
                ["cargo", "run", "--quiet", "--"] + args,
                cwd=rust_root,
                text=True,
                capture_output=True,
                env=env,
                check=False,
            )
            if result.returncode != 0:
                raise RuntimeError(
                    f"codeatlas-rs exited {result.returncode}: {result.stdout}\\n{result.stderr}"
                )
            return result.stdout

        map_payload = json.loads(run_cargo(["map", str(repo), "--json"]))
        assert map_payload["status"] == "ok"
        assert map_payload["data"]["file_count"] == 3
        assert map_payload["data"]["repo_root"] == str(repo)
        assert map_payload["data"]["stale"] is False

        cache_path = repo / ".codeatlas" / "cache" / "map.json"
        assert cache_path.exists()

        diff_payload = json.loads(run_cargo(["diff", "--base", "HEAD~1", str(repo), "--content", "code", "--top-k", "3", "--json"]))
        assert diff_payload["status"] == "ok"
        assert diff_payload["data"]["repo"] == str(repo)
        assert diff_payload["data"]["base"] == "HEAD~1"
        assert diff_payload["data"]["cached"] is False
        assert set(diff_payload["data"].keys()) >= {
            "repo",
            "base",
            "cached",
            "content_types",
            "top_k",
            "changes",
            "rows",
        }
        assert "added" in diff_payload["data"]["changes"]

        py_map_output = run_cargo(["search", "compute_score", str(repo), "--content", "code", "--top-k", "3", "--json"])
        search_payload = json.loads(py_map_output)
        assert search_payload["status"] == "ok"
        assert search_payload["data"]["map_used"] is True
        assert search_payload["data"]["stale_map"] is False
        assert search_payload["data"]["result_count"] >= 1
        assert search_payload["data"]["hits"][0]["file_path"] in {"src/main.py", "notes.md", "config.yml"}

        # Ensure map/search payload keys align with Python contract fields.
        assert set(map_payload["data"].keys()) >= {
            "file_count",
            "symbol_count",
            "cache_path",
            "stale_files",
            "stale",
            "repo_root",
        }
        assert set(search_payload["data"].keys()) >= {
            "query",
            "repo",
            "content_types",
            "top_k",
            "result_count",
            "map_used",
            "stale_map",
            "hits",
        }
