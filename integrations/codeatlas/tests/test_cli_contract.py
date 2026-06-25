"""Contract tests for agent-facing CLI outputs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"


def _run_cli(repo: Path, args: list[str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{SRC_ROOT}{os.pathsep}{env.get('PYTHONPATH', '')}"
    result = subprocess.run(
        [sys.executable, "-m", "codeatlas", *args],
        cwd=str(repo),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"codeatlas exited {result.returncode}: {result.stdout}\\n{result.stderr}"
        )
    return result


def _run_cli_any(repo: Path, args: list[str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{SRC_ROOT}{os.pathsep}{env.get('PYTHONPATH', '')}"
    result = subprocess.run(
        [sys.executable, "-m", "codeatlas", *args],
        cwd=str(repo),
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    return result


def _validate_envelope(payload: dict, *, command: str, status: str) -> None:
    assert isinstance(payload, dict)
    assert payload["schema_version"] == 1
    assert payload["command"] == command
    assert payload["status"] == status
    assert isinstance(payload["elapsed_ms"], int)
    assert payload["elapsed_ms"] >= 0
    if status == "ok":
        assert "data" in payload
        assert isinstance(payload["data"], dict)
        assert "error" not in payload or payload["error"] is None
    else:
        assert "error" in payload
        assert isinstance(payload["error"], dict)
        assert isinstance(payload["error"].get("code"), str)
        assert isinstance(payload["error"].get("message"), str)


def _validate_map_payload(payload: dict) -> None:
    data = payload["data"]
    assert set(data.keys()) >= {
        "file_count",
        "symbol_count",
        "cache_path",
        "stale_files",
        "stale",
        "repo_root",
    }
    assert isinstance(data["file_count"], int)
    assert isinstance(data["symbol_count"], int)
    assert isinstance(data["cache_path"], str)
    assert data["cache_path"].endswith(".codeatlas/cache/map.json")
    assert isinstance(data["stale_files"], list)
    assert all(isinstance(item, str) for item in data["stale_files"])
    assert isinstance(data["stale"], bool)
    assert isinstance(data["repo_root"], str)


def _validate_search_payload(payload: dict) -> None:
    data = payload["data"]
    assert isinstance(data["query"], str)
    assert isinstance(data["repo"], str)
    assert isinstance(data["content_types"], list)
    assert all(isinstance(item, str) for item in data["content_types"])
    assert isinstance(data["top_k"], int)
    assert isinstance(data["result_count"], int)
    assert isinstance(data["map_used"], bool)
    assert isinstance(data["stale_map"], bool)
    assert isinstance(data["hits"], list)
    for hit in data["hits"]:
        assert set(hit.keys()) >= {
            "file_path",
            "start_line",
            "end_line",
            "score",
            "chunk",
            "query",
            "content_type",
        }
        assert isinstance(hit["file_path"], str)
        assert isinstance(hit["start_line"], int)
        assert isinstance(hit["end_line"], int)
        assert isinstance(hit["score"], float)
        assert isinstance(hit["chunk"], str)
        assert isinstance(hit["query"], str)
        assert isinstance(hit["content_type"], str)


def _validate_diff_payload(payload: dict) -> None:
    data = payload["data"]
    assert set(data.keys()) >= {
        "repo",
        "base",
        "cached",
        "content_types",
        "top_k",
        "changes",
        "rows",
    }
    assert isinstance(data["repo"], str)
    assert isinstance(data["base"], str)
    assert isinstance(data["cached"], bool)
    assert isinstance(data["content_types"], list)
    assert all(isinstance(item, str) for item in data["content_types"])
    assert isinstance(data["top_k"], int)
    assert isinstance(data["changes"], dict)
    assert set(data["changes"].keys()) >= {"added", "modified", "deleted", "renamed", "copied"}
    for key in ("added", "modified", "deleted", "renamed", "copied"):
        assert isinstance(data["changes"][key], int)
    assert isinstance(data["rows"], list)
    for row in data["rows"]:
        assert set(row.keys()) >= {"status", "path", "base_path", "symbols", "suggestions"}
        assert row["status"] in {"added", "modified", "deleted", "renamed", "copied"}
        assert isinstance(row["path"], str)
        assert isinstance(row["base_path"], str)
        assert isinstance(row["symbols"], list)
        assert all(isinstance(item, str) for item in row["symbols"])
        assert isinstance(row["suggestions"], list)


def test_contract_map_search_diff_json_shape() -> None:
    with TemporaryDirectory() as tmp:
        repo = Path(tmp)
        (repo / "src").mkdir()
        (repo / "src" / "main.py").write_text(
            "def compute_score(v):\n"
            "    return v * 2\n"
        )
        (repo / "notes.md").write_text("CodeAtlas map/search contract test.\n")
        (repo / "config.yml").write_text("feature: enabled\n")

        map_payload = json.loads(_run_cli(repo, ["map", ".", "--json"]).stdout)
        _validate_envelope(map_payload, command="map", status="ok")
        _validate_map_payload(map_payload)
        assert set(map_payload.keys()) >= {
            "schema_version",
            "command",
            "status",
            "elapsed_ms",
            "data",
        }

        search_payload = json.loads(
            _run_cli(repo, ["search", "compute_score", ".", "--content", "code", "--top-k", "3", "--json"]).stdout
        )
        _validate_envelope(search_payload, command="search", status="ok")
        _validate_search_payload(search_payload)
        hits = search_payload["data"]["hits"]
        assert hits, "search should return at least one hit for seeded query"
        hit = hits[0]
        assert set(hit.keys()) >= {
            "file_path",
            "start_line",
            "end_line",
            "score",
            "chunk",
            "query",
            "content_type",
        }
        assert isinstance(hit["start_line"], int)
        assert isinstance(hit["end_line"], int)
        assert hit["file_path"] in {"src/main.py", "notes.md", "config.yml"}

        diff_payload = json.loads(_run_cli(repo, ["diff", "--base", "HEAD~1", "--json", "."]).stdout)
        _validate_envelope(diff_payload, command="diff", status="ok")
        _validate_diff_payload(diff_payload)


def test_contract_search_without_map_is_stable_error_payload() -> None:
    with TemporaryDirectory() as tmp:
        repo = Path(tmp)
        (repo / "src").mkdir()
        (repo / "src" / "main.py").write_text("print('x')\n")

        # Force an error path that still follows contract.
        result = _run_cli_any(repo, ["diff", "--base", "HEAD~1", "--json", str(repo / "missing_repo")])
        assert result.returncode != 0
        payload = json.loads(result.stdout)
        _validate_envelope(payload, command="diff", status="error")
