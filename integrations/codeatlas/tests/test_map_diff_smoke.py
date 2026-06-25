"""Minimal smoke tests for CodeAtlas map/search/diff flows."""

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
        raise RuntimeError(f"codeatlas exited {result.returncode}: {result.stdout}\\n{result.stderr}")
    return result


def _run_git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, text=True, capture_output=True)


def test_map_and_search_smoke() -> None:
    with TemporaryDirectory() as tmp:
        repo = Path(tmp)
        (repo / "src").mkdir()
        (repo / "src" / "main.py").write_text(
            "def compute_score(v):\n"
            "    return v * 2\n"
        )
        (repo / "notes.md").write_text("CodeAtlas map/search smoke test.\n")
        (repo / "config.yml").write_text("feature: enabled\n")

        map_result = _run_cli(repo, ["map", ".", "--json"])
        map_payload = json.loads(map_result.stdout)
        assert map_payload["status"] == "ok"
        assert map_payload["data"]["file_count"] == 3
        assert map_payload["data"]["symbol_count"] == 1
        cache_path = repo / ".codeatlas" / "cache" / "map.json"
        assert cache_path.exists()

        cache_payload = json.loads(cache_path.read_text(encoding="utf-8"))
        assert cache_payload["schema_version"] == 1
        assert cache_payload["stale"] is False
        assert isinstance(cache_payload["inverted_index"], dict)

        search_payload = json.loads(
            _run_cli(repo, ["search", "compute_score", ".", "--content", "code", "--top-k", "3", "--json"]).stdout
        )
        assert search_payload["status"] == "ok"
        assert isinstance(search_payload["data"]["hits"], list)
        assert any(item["file_path"] == "src/main.py" for item in search_payload["data"]["hits"])


def test_diff_git_smoke() -> None:
    with TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _run_git(repo, "init")
        _run_git(repo, "config", "user.email", "test@example.com")
        _run_git(repo, "config", "user.name", "CodeAtlas")

        (repo / "app.py").write_text("def one():\n    return 1\n")
        _run_git(repo, "add", "app.py")
        _run_git(repo, "commit", "-m", "init")

        # Unstaged path change should appear in default diff mode.
        (repo / "app.py").write_text("def one():\n    return 2\n")
        diff_payload = json.loads(_run_cli(repo, ["diff", "--json"]).stdout)
        assert diff_payload["status"] == "ok"
        assert diff_payload["data"]["changes"]["modified"] == 1
        assert any(item["status"] == "modified" and item["path"] == "app.py" for item in diff_payload["data"]["rows"])

        # Stage same change and confirm cached mode sees it as modified.
        _run_git(repo, "add", "app.py")

        cached_payload = json.loads(_run_cli(repo, ["diff", "--cached", "--json"]).stdout)
        assert cached_payload["status"] == "ok"
        assert cached_payload["data"]["changes"]["modified"] == 1
        assert any(item["status"] == "modified" and item["path"] == "app.py" for item in cached_payload["data"]["rows"])

        # Reset staging and modify again to ensure default remains healthy.
        (repo / "app.py").write_text("def one():\n    return 3\n")
        diff_payload = json.loads(_run_cli(repo, ["diff", "--json"]).stdout)
        assert diff_payload["status"] == "ok"
        assert diff_payload["data"]["changes"]["modified"] == 1
        assert any(item["status"] == "modified" and item["path"] == "app.py" for item in diff_payload["data"]["rows"])

        _run_git(repo, "add", "app.py")
        cached_payload = json.loads(_run_cli(repo, ["diff", "--cached", "--json"]).stdout)
        assert cached_payload["status"] == "ok"
        assert cached_payload["data"]["changes"]["modified"] == 1
        assert any(item["status"] == "modified" and item["path"] == "app.py" for item in cached_payload["data"]["rows"])


def test_diff_non_git_fallback_smoke() -> None:
    with TemporaryDirectory() as tmp:
        repo = Path(tmp)
        (repo / "scratch.txt").write_text("hello world\n")
        diff_payload = json.loads(_run_cli(repo, ["diff", "--json"]).stdout)
        assert diff_payload["status"] == "ok"
        assert diff_payload["data"]["changes"]["added"] == 1
        assert diff_payload["data"]["rows"][0]["status"] == "added"
        assert diff_payload["data"]["rows"][0]["path"] == "scratch.txt"
