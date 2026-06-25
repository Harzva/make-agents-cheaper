#!/usr/bin/env python3
"""Reconciliation check for Python and Rust `codeatlas diff --json` outputs and search overlap."""

from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RUST_ROOT = PROJECT_ROOT / "codeatlas-rs"
SRC_ROOT = PROJECT_ROOT / "src"
RECON_REPORT = PROJECT_ROOT / ".codeatlas" / "reports" / "diff_recon.json"


def _run_python(repo: Path, args: list[str]) -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = f"{SRC_ROOT}{os.pathsep}{env.get('PYTHONPATH', '')}"
    result = subprocess.run(
        ["python", "-m", "codeatlas", *args],
        cwd=str(repo),
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"python codeatlas failed: {result.stdout}\n{result.stderr}")
    return json.loads(result.stdout)


def _run_rust(repo: Path, args: list[str]) -> dict:
    result = subprocess.run(
        ["cargo", "run", "--manifest-path", str(RUST_ROOT / "Cargo.toml"), "--quiet", "--", *args],
        cwd=str(RUST_ROOT),
        text=True,
        capture_output=True,
        env=os.environ.copy(),
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"codeatlas-rs failed: {result.stdout}\n{result.stderr}")
    return json.loads(result.stdout)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, text=True, capture_output=True)


def _normalize_content_types(values: list[str]) -> list[str]:
    normalized = set(values)
    if "all" in normalized:
        return ["all"]
    return sorted(normalized)


def _normalize_rows(rows: list[dict]) -> dict[tuple[str, str, str], dict]:
    out: dict[tuple[str, str, str], dict] = {}
    for row in rows:
        key = (row["status"], row["path"], row["base_path"])
        out[key] = {
            "symbols": sorted(row.get("symbols", [])),
            "suggestion_count": len(row.get("suggestions", [])),
        }
    return out


def _normalize_hit_id(hit: dict) -> str:
    return f"{hit.get('file_path', '')}:{hit.get('start_line', -1)}-{hit.get('end_line', -1)}:{hit.get('content_type', '')}:{hit.get('query', '')}"


def _top_k_overlap(first: list[dict], second: list[dict], top_k: int) -> dict:
    lhs = [_normalize_hit_id(hit) for hit in first[:top_k]]
    rhs = [_normalize_hit_id(hit) for hit in second[:top_k]]
    lhs_set = set(lhs)
    rhs_set = set(rhs)
    overlap = sorted(lhs_set & rhs_set)
    denom = min(len(lhs), len(rhs), max(top_k, 0))
    overlap_rate = float(len(overlap)) / denom if denom else 0.0
    return {
        "top_k": int(top_k),
        "count_a": len(first),
        "count_b": len(second),
        "truncated_a": len(lhs),
        "truncated_b": len(rhs),
        "overlap_count": len(overlap),
        "overlap_rate": overlap_rate,
        "overlap_rate_pct": overlap_rate * 100,
        "overlap_keys": overlap,
    }


def _run_search_compare(repo: Path, *, query: str, top_k: int = 3, content: str = "all") -> tuple[dict, dict, dict]:
    args = ["search", query, "--top-k", str(top_k), "--content", content, "--json", str(repo)]
    py_payload = _run_python(repo, args)
    rs_payload = _run_rust(repo, args)

    assert py_payload["status"] == "ok", py_payload
    assert rs_payload["status"] == "ok", rs_payload
    assert py_payload["command"] == "search"
    assert rs_payload["command"] == "search"
    assert py_payload["data"]["query"] == query
    assert rs_payload["data"]["query"] == query
    assert py_payload["data"]["top_k"] == top_k
    assert rs_payload["data"]["top_k"] == top_k
    assert _normalize_content_types(py_payload["data"]["content_types"]) == _normalize_content_types(
        rs_payload["data"]["content_types"]
    )

    py_hits = py_payload["data"]["hits"]
    rs_hits = rs_payload["data"]["hits"]
    overlap = _top_k_overlap(py_hits, rs_hits, top_k=top_k)
    return py_payload, rs_payload, overlap


def _append_report(results: list[dict]) -> None:
    existing: dict
    if RECON_REPORT.exists():
        try:
            existing = json.loads(RECON_REPORT.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}
        if not isinstance(existing, dict):
            existing = {}
    else:
        existing = {}

    history = existing.get("history", [])
    if not isinstance(history, list):
        history = []

    history.append({
        "timestamp": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "results": results,
    })
    history = history[-20:]

    payload = {
        "schema_version": 1,
        "generated_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "report_file": str(RECON_REPORT),
        "summary": {
            "search_queries": sorted({entry["search"]["query"] for entry in results}),
            "search_overlap_rates": [entry["search"]["top_k_overlap"]["overlap_rate"] for entry in results],
        },
        "history": history,
    }
    RECON_REPORT.parent.mkdir(parents=True, exist_ok=True)
    RECON_REPORT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"reconcile report: {RECON_REPORT}")


def _prepare_git_repo(repo: Path) -> None:
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "test")
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src" / "main.py").write_text("def one():\n    return 1\n")
    (repo / "notes.md").write_text("agent notes\n")
    (repo / "config.yml").write_text("feature: baseline\n")
    _git(repo, "add", "src/main.py", "notes.md", "config.yml")
    _git(repo, "commit", "-m", "init")

    # Unstaged change + added file.
    (repo / "src" / "main.py").write_text("def one():\n    return 2\n")
    (repo / "helper.py").write_text("def two():\n    return 2\n")


def _prepare_git_repo_for_cached(repo: Path) -> None:
    # Build a second revision for cached mode validation.
    (repo / "src" / "main.py").write_text("def one():\n    return 3\n")
    (repo / "notes.md").write_text("agent notes updated\n")
    _git(repo, "add", "src/main.py", "notes.md", "helper.py")


def _reconcile_once(repo: Path, *, cached: bool, base: str = "HEAD~1") -> None:
    args = [
        "--base",
        base,
        "--content",
        "all",
        "--top-k",
        "3",
        "--json",
        str(repo),
    ]
    if cached:
        args.insert(0, "--cached")

    py_payload = _run_python(repo, ["diff", *args])
    rs_payload = _run_rust(repo, ["diff", *args])

    assert py_payload["status"] == "ok", py_payload
    assert rs_payload["status"] == "ok", rs_payload

    assert py_payload["data"]["base"] == base
    assert py_payload["data"]["cached"] == cached
    assert py_payload["command"] == "diff"
    assert isinstance(py_payload["data"].get("changes", {}), dict)
    assert isinstance(py_payload["data"].get("rows", []), list)

    assert rs_payload["data"]["base"] == base
    assert rs_payload["data"]["cached"] == cached
    assert rs_payload["command"] == "diff"
    assert isinstance(rs_payload["data"].get("changes", {}), dict)
    assert isinstance(rs_payload["data"].get("rows", []), list)

    assert py_payload["data"]["base"] == rs_payload["data"]["base"]
    assert py_payload["data"]["cached"] == rs_payload["data"]["cached"]
    assert py_payload["data"]["top_k"] == rs_payload["data"]["top_k"] == 3
    assert _normalize_content_types(py_payload["data"]["content_types"]) == _normalize_content_types(
        rs_payload["data"]["content_types"]
    )
    assert py_payload["data"]["changes"] == rs_payload["data"]["changes"]

    py_rows = _normalize_rows(py_payload["data"]["rows"])
    rs_rows = _normalize_rows(rs_payload["data"]["rows"])
    assert set(py_rows.keys()) == set(rs_rows.keys())
    for key in py_rows:
        assert py_rows[key]["symbols"] == rs_rows[key]["symbols"]
        assert py_rows[key]["suggestion_count"] == rs_rows[key]["suggestion_count"]

    py_search, rs_search, search_overlap = _run_search_compare(repo, query="return", top_k=3, content="all")
    assert py_search["data"]["result_count"] >= 0
    assert rs_search["data"]["result_count"] >= 0

    return {
        "base": base,
        "cached": cached,
        "diff": {
            "data": py_payload["data"],
            "rows_count": len(py_payload["data"]["rows"]),
        },
        "search": {
            "query": "return",
            "python": {
                "top_k": py_search["data"]["top_k"],
                "result_count": py_search["data"]["result_count"],
                "result_prefix": [_normalize_hit_id(h) for h in py_search["data"]["hits"][:3]],
            },
            "rust": {
                "top_k": rs_search["data"]["top_k"],
                "result_count": rs_search["data"]["result_count"],
                "result_prefix": [_normalize_hit_id(h) for h in rs_search["data"]["hits"][:3]],
            },
            "top_k_overlap": search_overlap,
        },
    }


def main() -> int:
    if shutil.which("cargo") is None:
        raise SystemExit("SKIP: cargo not found")
    if not RUST_ROOT.exists():
        raise SystemExit("ERROR: codeatlas-rs crate not found")

    with TemporaryDirectory() as tmp:
        repo = Path(tmp)
        _prepare_git_repo(repo)
        results = []
        results.append(_reconcile_once(repo, cached=False, base="HEAD~1"))
        _prepare_git_repo_for_cached(repo)
        results.append(_reconcile_once(repo, cached=True, base="HEAD~1"))
        _append_report(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
