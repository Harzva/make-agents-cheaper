"""Diff-aware helpers for CodeAtlas."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from .core import ContentType, SearchHit


@dataclass
class ChangeFile:
    status: str
    path: str
    base_path: str | None = None


def _run_git_diff(repo_root: Path, args: List[str]) -> str:
    cmd = ["git", "-C", str(repo_root), "diff", *args]
    return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL)


def _fallback_non_git_change_set(repo_root: Path, max_files: int | None = None) -> Dict[str, List[ChangeFile]]:
    try:
        from .core import _iter_indexable_files
    except Exception:
        return {"added": [], "modified": [], "deleted": [], "renamed": [], "copied": []}

    change_files = [
        ChangeFile("modified", rel.resolve().relative_to(repo_root).as_posix())
        for rel in _iter_indexable_files(repo_root, [ContentType.CODE, ContentType.DOCS, ContentType.CONFIG])
    ]
    if max_files is not None and max_files > 0:
        change_files = change_files[:max_files]
    return {"added": change_files, "modified": [], "deleted": [], "renamed": [], "copied": []}


def compute_git_change_set(
    repo: str = ".",
    *,
    base: str | None = None,
    cached: bool = False,
    max_files: int | None = None,
) -> Dict[str, List[ChangeFile]]:
    repo_root = Path(repo).expanduser().resolve()
    if not repo_root.exists():
        raise FileNotFoundError(f"repository not found: {repo}")

    args = ["--name-status"]
    if cached:
        args.append("--cached")
        if base and base != "HEAD~1":
            args.append(base)
    else:
        if base:
            args.append(base)
        else:
            args.append("HEAD~1")

    raw = None
    try:
        raw = _run_git_diff(repo_root, args)
    except Exception as exc:
        if not cached and base == "HEAD~1":
            try:
                raw = _run_git_diff(repo_root, ["--name-status"])
            except Exception as fallback_exc:
                if not (repo_root / ".git").exists():
                    return _fallback_non_git_change_set(repo_root, max_files=max_files)
                raise RuntimeError(f"compute diff failed for repo '{repo}': {fallback_exc}") from exc
        if raw is None:
            if not (repo_root / ".git").exists():
                return _fallback_non_git_change_set(repo_root, max_files=max_files)
            raise RuntimeError(f"compute diff failed for repo '{repo}': {exc}") from exc
    out = {"added": [], "modified": [], "deleted": [], "renamed": [], "copied": []}

    for line in [item for item in raw.splitlines() if item.strip()]:
        parts = line.split("\t")
        status = parts[0]
        if status.startswith("A"):
            if len(parts) > 1:
                out["added"].append(ChangeFile("added", parts[1]))
        elif status.startswith("M"):
            if len(parts) > 1:
                out["modified"].append(ChangeFile("modified", parts[1]))
        elif status.startswith("D"):
            if len(parts) > 1:
                out["deleted"].append(ChangeFile("deleted", parts[1]))
        elif status.startswith("R"):
            if len(parts) > 2:
                out["renamed"].append(ChangeFile("renamed", parts[2], base_path=parts[1]))
        elif status.startswith("C"):
            if len(parts) > 2:
                out["copied"].append(ChangeFile("copied", parts[2], base_path=parts[1]))

    if max_files is not None and max_files > 0:
        for key in out:
            out[key] = out[key][:max_files]
    return out


def _symbol_summary_for_file(path: str, cache_payload: dict | None) -> List[dict]:
    if not cache_payload:
        return []
    symbols = [item for item in cache_payload.get("symbols", []) if isinstance(item, dict)]
    return [item for item in symbols if item.get("file") == path]


def _suggest_for_file(
    file_path: str,
    repo_root: str,
    *,
    content_types: List[str] | None = None,
    top_k: int = 3,
) -> List[SearchHit]:
    from .core import search_in_repo

    query = Path(file_path).name
    try:
        return search_in_repo(query=query, repo=repo_root, top_k=top_k, content_types=content_types or [ContentType.CODE.value])
    except Exception:
        return []


def render_diff_summary(
    change_set: Dict[str, List[ChangeFile]],
    repo: str = ".",
    *,
    cache_payload: dict | None = None,
    content_types: List[str] | None = None,
    top_k: int = 3,
    include_suggestions: bool = True,
) -> List[tuple]:
    rows: List[tuple] = []
    for change in change_set.get("added", []):
        rows.append(("added", change.path, ""))
    for change in change_set.get("modified", []):
        rows.append(("modified", change.path, ""))
    for change in change_set.get("deleted", []):
        rows.append(("deleted", change.path, ""))
    for change in change_set.get("renamed", []):
        rows.append(("renamed", change.path, change.base_path or ""))
    for change in change_set.get("copied", []):
        rows.append(("copied", change.path, change.base_path or ""))

    summary: List[tuple] = []
    for status, path, base_path in rows:
        symbols = _symbol_summary_for_file(path, cache_payload)
        symbol_names = [
            f"{entry.get('name')}({entry.get('start_line')}-{entry.get('end_line')})"
            for entry in symbols[:3]
            if isinstance(entry, dict)
        ]
        suggestions = (
            _suggest_for_file(
                path,
                repo,
                content_types=content_types or [ContentType.CODE.value],
                top_k=top_k,
            )
            if include_suggestions
            else []
        )
        summary.append((status, path, base_path, symbol_names, suggestions))
    return summary
