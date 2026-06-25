#!/usr/bin/env python3
"""Ablation benchmark harness for CodeAtlas vs baseline backends.

Supports query plan schemas:
- new: {"repos": [{"repo": "...", "tasks": [...]}, ...]}
- legacy: {"queries": [...]} (flat)
- direct: [...] (legacy flat)

Each query supports baseline lists and optional sota section:
{
  "id": "q1",
  "repo": "foo",
  "category": "codemap|coderesearch|codediff",
  "query": "...",
  "top_k": 5,
  "baseline_preference": ["codeatlas", "codeatlas_compact", "codeatlas_related", "codeatlas_related_compact", "rg_read", "rg_terms", "full_context", "mcp_code_graph", "codegraphcontext"],
  "expected_patterns": ["src/**/*.py", "README.md"],
  "mode": "search|find_related",
  "seed_path": "src/foo.py",
  "seed_line": 42,
  "codeatlas_content_types": ["code", "docs", "config", "all"],
  "sota": {
     "mcp_code_graph": {"tool": "nodes-semantic-search", "repo_ref": "..."},
     "codegraphcontext": {"tool": "find_code", "repo_path_hint": "..."}
  }
}
"""

from __future__ import annotations

import argparse
import asyncio
import fnmatch
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TOP_K = 5
DEFAULT_TIMEOUT = 30.0
DEFAULT_MCP_TIMEOUT = 25.0


@dataclass
class BaselineResult:
    status: str
    elapsed_ms: int
    result_count: int = 0
    estimated_tokens: int = 0
    precision_at_k: float | None = None
    recall_at_k: float | None = None
    first_relevant_rank: int | None = None
    hits: list[dict[str, Any]] | None = None
    raw_text: str | None = None
    overlap_with_codeatlas: dict[str, Any] | None = None
    error: str | None = None


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_path(value: str) -> str:
    normalized = value.replace("\\", "/").strip()
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def _estimate_tokens(text: str) -> int:
    if not text:
        return 0
    try:
        import tiktoken

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        return len(re.findall(r"\S+", text))


def _build_env(repo_root: Path | None, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    # Keep imports using the local source tree when needed.
    src_path = str(PROJECT_ROOT / "src")
    if src_path not in env.get("PYTHONPATH", ""):
        prev = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{src_path}:{prev}" if prev else src_path
    if repo_root is not None:
        repo_path = str(repo_root)
        env.setdefault("PYTHONPATH", src_path)
        if repo_path not in env.get("CDPATH", ""):
            env["CDPATH"] = repo_path
    if extra:
        env.update(extra)
    return env


def _repo_file_set(repo_root: Path) -> set[str]:
    ignore_dirs = {".git", ".venv", "node_modules", ".codeatlas", "dist", "build", "__pycache__"}
    files: set[str] = set()
    for base, dirs, filenames in os.walk(repo_root):
        dirs[:] = [d for d in dirs if d not in ignore_dirs]
        for name in filenames:
            file_path = Path(base) / name
            rel = file_path.relative_to(repo_root).as_posix()
            files.add(rel)
    return files


def _expand_expected_patterns(expected_patterns: list[str], repo_files: set[str]) -> set[str]:
    expected: set[str] = set()
    if not expected_patterns:
        return expected

    for pattern in expected_patterns:
        pat = _normalize_path(pattern)
        matched = False
        for rel in repo_files:
            if fnmatch.fnmatch(rel, pat):
                expected.add(rel)
                matched = True
        if not matched and pat in repo_files:
            expected.add(pat)
    return expected


def _compute_hit_scores(hits: list[dict[str, Any]], expected_patterns: list[str], repo_files: set[str], top_k: int) -> dict[str, Any]:
    expected = _expand_expected_patterns(expected_patterns or [], repo_files)
    if top_k <= 0:
        top_k = len(hits)

    if not expected:
        return {
            "precision_at_k": None,
            "recall_at_k": None,
            "first_relevant_rank": None,
            "overlap_paths": [],
            "relevant_paths_count": 0,
        }

    retrieved = [
        _normalize_path(item.get("file_path") or item.get("path") or "")
        for item in hits[:top_k]
        if isinstance(item, dict)
    ]
    retrieved = [item for item in retrieved if item]
    if not retrieved:
        return {
            "precision_at_k": 0.0,
            "recall_at_k": 0.0,
            "first_relevant_rank": None,
            "overlap_paths": [],
            "relevant_paths_count": len(expected),
        }

    overlap = [item for item in retrieved if item in expected]
    denom = min(len(retrieved), top_k)
    precision_at_k = len(overlap) / denom if denom else 0.0
    recall_at_k = len(overlap) / len(expected) if expected else 0.0
    first_rank = None
    overlap_set = set(overlap)
    for idx, path in enumerate(retrieved, start=1):
        if path in overlap_set:
            first_rank = idx
            break

    return {
        "precision_at_k": precision_at_k,
        "recall_at_k": recall_at_k,
        "first_relevant_rank": first_rank,
        "overlap_paths": sorted(overlap),
        "relevant_paths_count": len(expected),
    }


def _top_k_overlap(primary: list[dict[str, Any]], secondary: list[dict[str, Any]], top_k: int) -> dict[str, Any]:
    lhs = [
        _normalize_path(item.get("file_path") or item.get("path") or "")
        for item in primary[:top_k]
        if isinstance(item, dict)
    ]
    rhs = [
        _normalize_path(item.get("file_path") or item.get("path") or "")
        for item in secondary[:top_k]
        if isinstance(item, dict)
    ]
    lhs = [item for item in lhs if item]
    rhs = [item for item in rhs if item]

    set_l = set(lhs)
    set_r = set(rhs)
    overlap = sorted(set_l & set_r)
    denom = min(len(lhs), len(rhs), max(top_k, 0))
    overlap_rate = len(overlap) / denom if denom else 0.0

    return {
        "top_k": int(top_k),
        "overlap_count": len(overlap),
        "overlap_rate": overlap_rate,
        "overlap_rate_pct": overlap_rate * 100.0,
        "overlap": overlap,
        "primary_count": len(lhs),
        "secondary_count": len(rhs),
    }


def _safe_json_loads(text: str) -> Any:
    text = text.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return None


def _collect_mcp_json_payloads(text: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for token in re.split(r"\n(?=\{)", text):
        parsed = _safe_json_loads(token)
        if isinstance(parsed, (dict, list)):
            out.append(parsed)  # type: ignore[arg-type]
    return out


def _extract_path_candidates(value: Any, out: set[str]) -> None:
    if isinstance(value, str):
        stripped = _normalize_path(value)
        if not stripped:
            return
        if any(ch in stripped for ch in "/\\") and "." in stripped:
            candidate = stripped.strip('"\'')
            if " " not in candidate:
                out.add(candidate)
        return

    if isinstance(value, dict):
        for item in value.values():
            _extract_path_candidates(item, out)
        return

    if isinstance(value, list):
        for item in value:
            _extract_path_candidates(item, out)


def _extract_hits_from_text(text: str, top_k: int, file_hint: str | None = None) -> list[dict[str, Any]]:
    if not text:
        return []

    # 1) direct path-like snippets in backticks
    collected: list[str] = []
    for m in re.findall(r"`([^`]+)`", text):
        candidate = _normalize_path(m)
        if not candidate or " " in candidate:
            continue
        if any(ch in candidate for ch in "/\\") and any(candidate.endswith(ext) for ext in (
            ".py", ".ts", ".js", ".tsx", ".jsx", ".md", ".rst", ".txt", ".toml", ".yml", ".yaml", ".json", ".java", ".go", ".c", ".cpp", ".h", ".hpp", ".rs", ".rb", ".sh", ".cpp")
        ):
            collected.append(candidate)

    # 2) tree-like output lines for folder listing.
    if "Repository" in text and "from" in text:
        for token in re.findall(r"from `([^`]+)`", text):
            token = _normalize_path(token)
            if token:
                collected.append(token)

    # 3) JSON parse and walk recursively
    parsed = _safe_json_loads(text)
    if parsed is not None:
        json_paths: set[str] = set()
        _extract_path_candidates(parsed, json_paths)
        collected.extend(sorted(json_paths))

    # 4) fallback: path-like token scan
    if not collected and file_hint:
        file_hint_norm = _normalize_path(file_hint)
        if file_hint_norm:
            collected.append(file_hint_norm)

    seen: set[str] = set()
    hits: list[dict[str, Any]] = []
    for rank, path in enumerate(collected, start=1):
        if path in seen:
            continue
        seen.add(path)
        chunk = text if len(text) <= 500 else text[:500]
        if not path:
            continue
        hits.append(
            {
                "file_path": path,
                "start_line": 1,
                "end_line": 1,
                "score": float(max(0, top_k - rank + 1) / max(top_k, 1)),
                "chunk": chunk,
                "query": "",
                "content_type": "code",
            }
        )
        if len(hits) >= top_k:
            break

    return hits


def _normalize_content_types(values: list[str] | None) -> list[str]:
    if not values:
        return ["all"]
    normalized = [value for value in values if value]
    if not normalized:
        return ["all"]
    return normalized


def _run_subprocess_json(
    command: list[str],
    *,
    cwd: Path,
    timeout: float = DEFAULT_TIMEOUT,
    env: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any], str]:
    env = env or os.environ.copy()
    start = time.perf_counter()
    proc = subprocess.run(
        command,
        cwd=str(cwd),
        env=env,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())

    payload = None
    output = proc.stdout.strip()
    if not output:
        raise RuntimeError("empty command output")

    # Some commands print logs; extract the last valid JSON object in stdout.
    for line in _extract_json_texts(output):
        try:
            payload = json.loads(line)
            break
        except Exception:
            continue

    if not isinstance(payload, dict):
        raise RuntimeError(f"command output is not json: {output[:256]}")
    return elapsed_ms, payload, output


def _extract_json_texts(text: str) -> list[str]:
    texts: list[str] = []
    candidates: list[str] = []
    i = 0
    while i < len(text):
        if text[i] != "{":
            i += 1
            continue

        depth = 0
        in_string = False
        escaped = False
        j = i
        while j < len(text):
            ch = text[j]
            if ch == '"' and not escaped:
                in_string = not in_string
            if not in_string:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        candidates.append(text[i : j + 1])
                        break
            if ch == "\\" and not escaped:
                escaped = True
            else:
                escaped = False
            j += 1
        i = j + 1

    # Prefer terminal json blocks first.
    texts.extend(reversed(candidates))
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    texts.extend(reversed(lines))
    return texts


def _run_codeatlas_search(repo_root: Path, query: str, top_k: int, content_types: list[str], *, timeout: float = DEFAULT_TIMEOUT) -> BaselineResult:
    command = [
        sys.executable,
        "-m",
        "codeatlas",
        "search",
        query,
        str(repo_root),
        "--json",
        "--top-k",
        str(top_k),
    ]
    for item in _normalize_content_types(content_types):
        command.extend(["--content", item])

    env = _build_env(repo_root)
    try:
        elapsed_ms, payload, _ = _run_subprocess_json(command, cwd=repo_root, timeout=timeout, env=env)
        if payload.get("status") != "ok":
            return BaselineResult(
                status="error",
                elapsed_ms=elapsed_ms,
                error=str(payload.get("error", "unknown error")),
            )
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        hits = data.get("hits", []) if isinstance(data, dict) else []
        tokens = _estimate_tokens(json.dumps(hits, ensure_ascii=False))
        return BaselineResult(
            status="ok",
            elapsed_ms=elapsed_ms,
            result_count=int(data.get("result_count", len(hits))),
            estimated_tokens=tokens,
            hits=list(hits),
        )
    except Exception as exc:
        return BaselineResult(status="error", elapsed_ms=0, error=str(exc))


def _compact_snippet(chunk: str, max_chars: int = 180) -> str:
    if not chunk:
        return ""

    lines: list[str] = []
    for raw in chunk.splitlines():
        # CodeAtlas chunks often contain "   12: text"; remove the rendered line
        # number because start/end lines are already represented structurally.
        cleaned = re.sub(r"^\s*\d+:\s?", "", raw).strip()
        if cleaned:
            lines.append(cleaned)
        if len(" ".join(lines)) >= max_chars:
            break

    snippet = " ".join(lines).strip()
    if len(snippet) > max_chars:
        snippet = snippet[: max_chars - 3].rstrip() + "..."
    return snippet


def _compact_codeatlas_hits(hits: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
    compact: list[dict[str, Any]] = []
    for rank, hit in enumerate(hits[:top_k], start=1):
        start_line = int(hit.get("start_line", 0) or 0)
        end_line = int(hit.get("end_line", start_line) or start_line)
        item: dict[str, Any] = {
            "rank": rank,
            "file_path": _normalize_hit_path(hit),
            "start_line": start_line,
            "end_line": end_line,
            "snippet": _compact_snippet(str(hit.get("chunk") or "")),
        }
        content_type = hit.get("content_type")
        if content_type:
            item["content_type"] = str(content_type)
        compact.append(item)
    return compact


def _run_codeatlas_compact(repo_root: Path, query: str, top_k: int, content_types: list[str], *, timeout: float = DEFAULT_TIMEOUT) -> BaselineResult:
    full = _run_codeatlas_search(
        repo_root,
        query=query,
        top_k=top_k,
        content_types=content_types,
        timeout=timeout,
    )
    if full.status != "ok":
        return full

    compact_hits = _compact_codeatlas_hits(full.hits or [], top_k)
    compact_payload = json.dumps(compact_hits, ensure_ascii=False, separators=(",", ":"))
    return BaselineResult(
        status="ok",
        elapsed_ms=full.elapsed_ms,
        result_count=full.result_count,
        estimated_tokens=_estimate_tokens(compact_payload),
        hits=compact_hits,
    )


def _run_codeatlas_find_related(
    repo_root: Path,
    seed_path: str,
    seed_line: int,
    top_k: int,
    content_types: list[str],
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> BaselineResult:
    command = [
        sys.executable,
        "-m",
        "codeatlas",
        "find-related",
        seed_path,
        str(seed_line),
        str(repo_root),
        "--json",
        "--top-k",
        str(top_k),
    ]
    for item in _normalize_content_types(content_types):
        command.extend(["--content", item])

    env = _build_env(repo_root)
    try:
        elapsed_ms, payload, _ = _run_subprocess_json(command, cwd=repo_root, timeout=timeout, env=env)
        if payload.get("status") != "ok":
            return BaselineResult(
                status="error",
                elapsed_ms=elapsed_ms,
                error=str(payload.get("error", "unknown error")),
            )
        data = payload.get("data", {}) if isinstance(payload, dict) else {}
        hits = data.get("hits", []) if isinstance(data, dict) else []
        tokens = _estimate_tokens(json.dumps(hits, ensure_ascii=False))
        return BaselineResult(
            status="ok",
            elapsed_ms=elapsed_ms,
            result_count=int(data.get("result_count", len(hits))),
            estimated_tokens=tokens,
            hits=list(hits),
        )
    except Exception as exc:
        return BaselineResult(status="error", elapsed_ms=0, error=str(exc))


def _run_codeatlas_find_related_compact(
    repo_root: Path,
    seed_path: str,
    seed_line: int,
    top_k: int,
    content_types: list[str],
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> BaselineResult:
    full = _run_codeatlas_find_related(
        repo_root,
        seed_path=seed_path,
        seed_line=seed_line,
        top_k=top_k,
        content_types=content_types,
        timeout=timeout,
    )
    if full.status != "ok":
        return full

    compact_hits = _compact_codeatlas_hits(full.hits or [], top_k)
    compact_payload = json.dumps(compact_hits, ensure_ascii=False, separators=(",", ":"))
    return BaselineResult(
        status="ok",
        elapsed_ms=full.elapsed_ms,
        result_count=full.result_count,
        estimated_tokens=_estimate_tokens(compact_payload),
        hits=compact_hits,
    )


def _run_codeatlas_map(repo_root: Path, *, timeout: float = DEFAULT_TIMEOUT) -> BaselineResult:
    command = [
        sys.executable,
        "-m",
        "codeatlas",
        "map",
        str(repo_root),
        "--json",
    ]
    env = _build_env(repo_root)
    try:
        elapsed_ms, payload, _ = _run_subprocess_json(command, cwd=repo_root, timeout=timeout, env=env)
        if payload.get("status") != "ok":
            return BaselineResult(status="error", elapsed_ms=elapsed_ms, error=str(payload.get("error", "unknown")))
        data = payload.get("data", {})
        file_count = int(data.get("file_count", 0) or 0)
        return BaselineResult(status="ok", elapsed_ms=elapsed_ms, result_count=file_count, estimated_tokens=0)
    except Exception as exc:
        return BaselineResult(status="error", elapsed_ms=0, error=str(exc))


def _run_rg_read(
    repo_root: Path,
    query: str,
    top_k: int,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> BaselineResult:
    if shutil_which("rg") is None:
        return BaselineResult(status="unavailable", elapsed_ms=0, error="rg executable not found")

    command = [
        "rg",
        "-n",
        "-F",
        query,
        ".",
    ]
    env = _build_env(None)
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            command,
            cwd=str(repo_root),
            env=env,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        elapsed_ms = int((time.perf_counter() - start) * 1000)
    except Exception as exc:
        return BaselineResult(status="error", elapsed_ms=0, error=str(exc))

    if proc.returncode not in (0, 1):
        return BaselineResult(
            status="error",
            elapsed_ms=elapsed_ms,
            error=(proc.stderr.strip() or proc.stdout.strip() or "rg failed"),
        )

    if proc.returncode == 1:
        return BaselineResult(status="ok", elapsed_ms=elapsed_ms, result_count=0, estimated_tokens=0, hits=[])

    hits: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split(":", 2)
        if len(parts) < 3:
            continue
        rel_path = _normalize_path(parts[0])
        if not rel_path or rel_path in seen:
            continue
        seen.add(rel_path)

        try:
            line_no = int(parts[1])
        except ValueError:
            line_no = 1

        target = (repo_root / rel_path)
        chunk = ""
        if target.exists():
            try:
                text = target.read_text(encoding="utf-8", errors="ignore")
                split = text.splitlines(keepends=True)
                start = max(0, line_no - 5)
                end = min(len(split), line_no + 4)
                chunk = "".join(split[start:end])
            except Exception:
                chunk = ""

        hits.append(
            {
                "file_path": rel_path,
                "start_line": line_no,
                "end_line": line_no,
                "score": float(max(0, top_k - len(hits)) / max(top_k, 1)),
                "chunk": chunk,
                "query": query,
                "content_type": "code",
            }
        )
        if len(hits) >= top_k:
            break

    tokens = _estimate_tokens("\n".join(hit["chunk"] for hit in hits))
    return BaselineResult(
        status="ok",
        elapsed_ms=elapsed_ms,
        result_count=len(hits),
        estimated_tokens=tokens,
        hits=hits,
    )


_RG_TERM_STOPWORDS = {
    "about",
    "after",
    "again",
    "against",
    "also",
    "and",
    "are",
    "because",
    "been",
    "being",
    "between",
    "both",
    "but",
    "can",
    "could",
    "does",
    "from",
    "had",
    "has",
    "have",
    "how",
    "into",
    "its",
    "only",
    "over",
    "should",
    "that",
    "the",
    "their",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "whose",
    "with",
    "whether",
    "where",
    "while",
    "will",
    "your",
}


def _query_terms(query: str) -> list[str]:
    terms: list[str] = []
    seen: set[str] = set()
    for term in re.findall(r"[A-Za-z][A-Za-z0-9_-]*", query.lower()):
        normalized = term.replace("_", "-")
        pieces = [piece for piece in normalized.split("-") if piece]
        for piece in pieces:
            if len(piece) < 3 or piece in _RG_TERM_STOPWORDS or piece in seen:
                continue
            seen.add(piece)
            terms.append(piece)
    return terms


def _run_rg_terms(
    repo_root: Path,
    query: str,
    top_k: int,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> BaselineResult:
    if shutil_which("rg") is None:
        return BaselineResult(status="unavailable", elapsed_ms=0, error="rg executable not found")

    terms = _query_terms(query)
    if not terms:
        return BaselineResult(status="ok", elapsed_ms=0, result_count=0, estimated_tokens=0, hits=[])

    env = _build_env(None)
    start = time.perf_counter()
    file_hits: dict[str, dict[str, Any]] = {}
    try:
        per_term_timeout = max(1.0, timeout / max(len(terms), 1))
        for term in terms:
            proc = subprocess.run(
                ["rg", "-n", "-i", "-F", term, "."],
                cwd=str(repo_root),
                env=env,
                text=True,
                capture_output=True,
                timeout=per_term_timeout,
                check=False,
            )
            if proc.returncode not in (0, 1):
                return BaselineResult(
                    status="error",
                    elapsed_ms=int((time.perf_counter() - start) * 1000),
                    error=(proc.stderr.strip() or proc.stdout.strip() or f"rg failed for term: {term}"),
                )
            if proc.returncode == 1:
                continue

            for line in proc.stdout.splitlines():
                if not line.strip():
                    continue
                parts = line.split(":", 2)
                if len(parts) < 3:
                    continue
                rel_path = _normalize_path(parts[0])
                if not rel_path:
                    continue
                try:
                    line_no = int(parts[1])
                except ValueError:
                    line_no = 1

                item = file_hits.setdefault(
                    rel_path,
                    {
                        "terms": set(),
                        "match_count": 0,
                        "first_line": line_no,
                    },
                )
                item["terms"].add(term)
                item["match_count"] += 1
                item["first_line"] = min(int(item["first_line"]), line_no)
    except Exception as exc:
        return BaselineResult(status="error", elapsed_ms=0, error=str(exc))

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    ranked = sorted(
        file_hits.items(),
        key=lambda kv: (-len(kv[1]["terms"]), -int(kv[1]["match_count"]), kv[0]),
    )

    hits: list[dict[str, Any]] = []
    for rel_path, item in ranked[:top_k]:
        line_no = int(item["first_line"])
        target = repo_root / rel_path
        chunk = ""
        if target.exists():
            try:
                text = target.read_text(encoding="utf-8", errors="ignore")
                split = text.splitlines(keepends=True)
                start_line = max(0, line_no - 5)
                end_line = min(len(split), line_no + 4)
                chunk = "".join(split[start_line:end_line])
            except Exception:
                chunk = ""

        hits.append(
            {
                "file_path": rel_path,
                "start_line": line_no,
                "end_line": line_no,
                "score": float(len(item["terms"])),
                "chunk": chunk,
                "query": query,
                "content_type": "code",
                "matched_terms": sorted(item["terms"]),
            }
        )

    tokens = _estimate_tokens("\n".join(hit["chunk"] for hit in hits))
    return BaselineResult(
        status="ok",
        elapsed_ms=elapsed_ms,
        result_count=len(hits),
        estimated_tokens=tokens,
        hits=hits,
    )


def _run_full_context(repo_root: Path, content_types: list[str]) -> BaselineResult:
    normalized = _normalize_content_types(content_types)
    start = time.perf_counter()
    hits: list[dict[str, Any]] = []
    all_text: list[str] = []

    for rel_path in sorted(_repo_file_set(repo_root)):
        target = repo_root / rel_path
        if not target.is_file():
            continue

        if "all" not in normalized:
            suffix = target.suffix.lower()
            is_docs = suffix in {".md", ".markdown", ".rst", ".txt", ".text", ".tex"}
            is_config = suffix in {".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".env"}
            if is_docs and "docs" not in normalized:
                continue
            if is_config and "config" not in normalized:
                continue
            if not (is_docs or is_config) and "code" not in normalized:
                continue

        try:
            text = target.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        all_text.append(text)
        hits.append(
            {
                "file_path": rel_path,
                "start_line": 1,
                "end_line": max(1, len(text.splitlines())),
                "score": 0.0,
                "chunk": text,
                "query": "",
                "content_type": "full_context",
            }
        )

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return BaselineResult(
        status="ok",
        elapsed_ms=elapsed_ms,
        result_count=len(hits),
        estimated_tokens=_estimate_tokens("\n".join(all_text)),
        hits=hits,
    )


def shutil_which(command_name: str) -> str | None:
    path = os.environ.get("PATH", "")
    for directory in path.split(os.pathsep):
        candidate = Path(directory) / command_name
        if candidate.exists() and os.access(candidate, os.X_OK):
            return str(candidate)
        if os.name == "nt":
            exe = candidate.with_suffix(".exe")
            if exe.exists() and os.access(exe, os.X_OK):
                return str(exe)
    return None


def _coerce_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _format_mcp_args_for_sota(
    baseline: str,
    tool_config: dict[str, Any],
    query: str,
) -> tuple[str, list[str], dict[str, Any]]:
    tool = str(tool_config.get("tool", "")).strip()
    if not tool:
        if baseline == "mcp_code_graph":
            tool = "nodes-semantic-search"
        elif baseline == "codegraphcontext":
            tool = "find_code"
        else:
            tool = ""

    tool_config_args = dict(tool_config)
    if "tool" in tool_config_args:
        tool_config_args.pop("tool")

    # Allow explicit task-level arguments override; otherwise map by tool name.
    arg_map: dict[str, dict[str, Any]] = {
        "nodes-semantic-search": {"query": query},
        "find_code": {"query": query},
        "folder-tree-structure": {"path": ""},
    }
    default_args = arg_map.get(tool, {"query": query})
    merged = {**default_args, **tool_config_args}
    if baseline == "codegraphcontext" and "repo_path" not in merged and "repo_path_hint" in tool_config:
        merged["repo_path"] = str(tool_config.get("repo_path_hint"))

    return tool, merged


def _build_mcp_command(baseline: str, repo_root: Path, config: dict[str, Any]) -> tuple[str, list[str], dict[str, str]]:
    if baseline == "mcp_code_graph":
        args = ["-y", "mcp-code-graph@latest"]
        repo_ref = config.get("repo_ref") or config.get("repo")
        if repo_ref:
            args.append(str(repo_ref))
        return (
            "npx",
            args,
            {"NODE_NO_WARNINGS": "1"},
        )

    # CodeGraphContext uses local source checkout entrypoint.
    command = sys.executable
    args = ["-m", "codegraphcontext.cli.main", "mcp", "start"]
    env = {
        "PYTHONPATH": f"{config.get('pythonpath', str(repo_root / 'src'))}:{os.environ.get('PYTHONPATH', '')}",
    }
    return (command, args, env)


def _normalize_hit_path(item: dict[str, Any]) -> str:
    return _normalize_path(str(item.get("file_path") or item.get("path") or ""))


async def _run_mcp_tool(
    baseline: str,
    repo_root: Path,
    query: str,
    tool_name: str,
    tool_args: dict[str, Any],
    *,
    top_k: int,
    timeout: float,
) -> BaselineResult:
    try:
        from mcp import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client
    except Exception as exc:  # pragma: no cover - optional dependency path
        return BaselineResult(
            status="unavailable",
            elapsed_ms=0,
            error=f"mcp python sdk unavailable: {exc}",
        )

    command, args, env_extra = _build_mcp_command(baseline, repo_root, {"repo": str(repo_root), **(tool_args or {})})
    env = _build_env(repo_root, extra=env_extra)

    async def invoke() -> BaselineResult:
        start = time.perf_counter()
        params = StdioServerParameters(command=command, args=args, cwd=str(repo_root), env=env)
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {entry.name for entry in tools.tools}
                if tool_name not in names:
                    raise RuntimeError(f"tool not found: {tool_name}")
                result = await session.call_tool(tool_name, tool_args)
                elapsed_ms = int((time.perf_counter() - start) * 1000)
                if getattr(result, "isError", False):
                    msg = str(result)
                    return BaselineResult(status="error", elapsed_ms=elapsed_ms, error=msg)

                # MCP text-based payloads.
                joined = "\n".join(
                    getattr(item, "text", str(item))
                    if not isinstance(item, dict)
                    else str(item.get("text", ""))
                    for item in getattr(result, "content", [])
                )
                hits = _extract_hits_from_text(joined, top_k=top_k)
                if not hits:
                    if isinstance(result.structuredContent, dict):
                        parsed = result.structuredContent
                        if "result" in parsed and isinstance(parsed["result"], str):
                            hits = _extract_hits_from_text(parsed["result"], top_k=top_k, file_hint=None)
                return BaselineResult(
                    status="ok",
                    elapsed_ms=elapsed_ms,
                    result_count=len(hits),
                    estimated_tokens=_estimate_tokens(joined),
                    hits=hits,
                    raw_text=joined,
                )

    try:
        return await asyncio.wait_for(invoke(), timeout=timeout)
    except TimeoutError:
        return BaselineResult(status="unavailable", elapsed_ms=0, error="mcp call timed out")
    except Exception as exc:
        msg = str(exc)
        lowered = msg.lower()
        if (
            "unavailable" in lowered
            or "MODULE_NOT_FOUND" in msg
            or "modulenotfound" in lowered
            or "no module named" in lowered
            or "cannot find" in msg
        ):
            return BaselineResult(status="unavailable", elapsed_ms=0, error=msg)
        return BaselineResult(status="error", elapsed_ms=0, error=msg)


def _run_baseline(
    baseline: str,
    repo_root: Path,
    query: str,
    top_k: int,
    content_types: list[str],
    sota: dict[str, Any],
    seed_path: str | None = None,
    seed_line: int | None = None,
    *,
    timeout: float,
    mcp_timeout: float,
) -> BaselineResult:
    if baseline in {"codeatlas", "codeatlas_full_json"}:
        return _run_codeatlas_search(
            repo_root,
            query=query,
            top_k=top_k,
            content_types=content_types,
            timeout=timeout,
        )

    if baseline == "codeatlas_related":
        if not seed_path or seed_line is None:
            return BaselineResult(status="error", elapsed_ms=0, error="codeatlas_related requires seed_path and seed_line")
        return _run_codeatlas_find_related(
            repo_root,
            seed_path=seed_path,
            seed_line=seed_line,
            top_k=top_k,
            content_types=content_types,
            timeout=timeout,
        )

    if baseline == "codeatlas_related_compact":
        if not seed_path or seed_line is None:
            return BaselineResult(status="error", elapsed_ms=0, error="codeatlas_related_compact requires seed_path and seed_line")
        return _run_codeatlas_find_related_compact(
            repo_root,
            seed_path=seed_path,
            seed_line=seed_line,
            top_k=top_k,
            content_types=content_types,
            timeout=timeout,
        )

    if baseline == "codeatlas_compact":
        return _run_codeatlas_compact(
            repo_root,
            query=query,
            top_k=top_k,
            content_types=content_types,
            timeout=timeout,
        )

    if baseline == "rg_read":
        return _run_rg_read(repo_root, query=query, top_k=top_k, timeout=timeout)

    if baseline == "rg_terms":
        return _run_rg_terms(repo_root, query=query, top_k=top_k, timeout=timeout)

    if baseline == "full_context":
        return _run_full_context(repo_root, content_types=content_types)

    if baseline == "mcp_code_graph":
        if shutil_which("npx") is None:
            return BaselineResult(
                status="unavailable",
                elapsed_ms=0,
                error="npx executable not found",
            )
        cfg = sota.get("mcp_code_graph", {}) if isinstance(sota, dict) else {}
        tool_name, args = _format_mcp_args_for_sota("mcp_code_graph", cfg, query)
        if cfg.get("tool") and "tool" not in args:
            tool_name = str(cfg.get("tool")).strip()
        result = asyncio.run(_run_mcp_tool("mcp_code_graph", repo_root, query, tool_name, args, top_k=top_k, timeout=mcp_timeout))
        return result

    if baseline == "codegraphcontext":
        if importlib.util.find_spec("codegraphcontext") is None:
            return BaselineResult(
                status="unavailable",
                elapsed_ms=0,
                error="python module codegraphcontext not installed",
            )
        cfg = sota.get("codegraphcontext", {}) if isinstance(sota, dict) else {}
        tool_name, args = _format_mcp_args_for_sota("codegraphcontext", cfg, query)
        if cfg.get("tool") and "tool" not in args:
            tool_name = str(cfg.get("tool")).strip()
        result = asyncio.run(
            _run_mcp_tool(
                "codegraphcontext",
                repo_root,
                query,
                tool_name,
                args,
                top_k=top_k,
                timeout=mcp_timeout,
            )
        )
        return result

    return BaselineResult(status="error", elapsed_ms=0, error=f"unsupported baseline: {baseline}")


def _normalize_query_entry(
    entry: dict[str, Any],
    repo_name: str | None,
    default_top_k: int,
    filter_category: set[str] | None = None,
) -> dict[str, Any] | None:
    if not isinstance(entry, dict):
        return None

    query = (entry.get("query") or "").strip()
    if not query:
        return None

    candidate_repo = entry.get("repo")
    if repo_name is not None and candidate_repo and str(candidate_repo) != str(repo_name):
        return None

    category = (entry.get("category") or "general").strip().lower()
    if filter_category and category not in filter_category:
        return None

    top_k = _coerce_int(entry.get("top_k"), default_top_k)
    content_types = _normalize_content_types(entry.get("content_types") or entry.get("codeatlas_content_types") or ["all"])
    expected_patterns = [str(item).strip() for item in (entry.get("expected_patterns") or []) if str(item).strip()]
    baseline_preference = [str(item) for item in (entry.get("baseline_preference") or []) if str(item)]
    if not baseline_preference:
        baseline_preference = ["codeatlas", "rg_read"]

    task = {
        "id": str(entry.get("id") or entry.get("query_id") or f"{candidate_repo or repo_name or 'repo'}-{entry.get('query')[:20].strip()}"),
        "repo": str(candidate_repo or repo_name or ""),
        "category": category,
        "mode": str(entry.get("mode") or "search").strip().lower(),
        "query": query,
        "top_k": top_k,
        "content_types": content_types,
        "baseline_preference": baseline_preference,
        "expected_patterns": expected_patterns,
        "seed_path": str(entry.get("seed_path") or entry.get("file_path") or "").strip(),
        "seed_line": _coerce_int(entry.get("seed_line") or entry.get("line"), 0),
        "relation_type": str(entry.get("relation_type") or "").strip(),
        "sota": entry.get("sota") if isinstance(entry.get("sota"), dict) else {},
        "codeatlas_content_types": content_types,
    }
    return task


def _load_query_plan(path: Path, repo_filters: set[str] | None, default_top_k: int, categories: set[str] | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    tasks: list[dict[str, Any]] = []
    schema = "legacy"

    if isinstance(raw, dict) and "repos" in raw:
        schema = "new"
        for repo_block in raw.get("repos", []):
            if not isinstance(repo_block, dict):
                continue
            repo_name = str(repo_block.get("repo") or "").strip()
            if not repo_name:
                continue
            if repo_filters and repo_name not in repo_filters:
                continue
            task_key = "tasks" if "tasks" in repo_block else "queries"
            for raw_task in repo_block.get(task_key, []):
                normalized = _normalize_query_entry(raw_task, repo_name, default_top_k, categories)
                if normalized:
                    tasks.append(normalized)

    elif isinstance(raw, dict) and "queries" in raw:
        schema = "legacy-queries-with-repos"
        for item in raw.get("queries", []):
            repo_name = item.get("repo") if isinstance(item, dict) else None
            if repo_filters and repo_name and str(repo_name) not in repo_filters:
                continue
            normalized = _normalize_query_entry(item, None, default_top_k, categories)
            if normalized:
                if repo_name and not normalized.get("repo"):
                    normalized["repo"] = str(repo_name)
                tasks.append(normalized)

    elif isinstance(raw, list):
        schema = "legacy-flat"
        for item in raw:
            normalized = _normalize_query_entry(item if isinstance(item, dict) else {}, None, default_top_k, categories)
            if normalized:
                tasks.append(normalized)

    elif isinstance(raw, dict):
        # One-off single task object.
        normalized = _normalize_query_entry(raw, None, default_top_k, categories)
        if normalized:
            tasks.append(normalized)

    return tasks, [schema]


def _to_dict(result: BaselineResult, repo_files: set[str], expected_patterns: list[str], top_k: int) -> dict[str, Any]:
    out: dict[str, Any] = {
        "status": result.status,
        "elapsed_ms": int(result.elapsed_ms),
        "result_count": int(result.result_count or 0),
        "estimated_tokens": int(result.estimated_tokens or 0),
        "precision_at_k": result.precision_at_k,
        "recall_at_k": result.recall_at_k,
        "first_relevant_rank": result.first_relevant_rank,
        "overlap_paths": result.hits,
    }
    if result.error:
        out["error"] = result.error
    if result.overlap_with_codeatlas:
        out["top_k_overlap"] = result.overlap_with_codeatlas
    if result.raw_text:
        out["raw_text_excerpt"] = result.raw_text[:1600]
    return out


def run_ablation(
    ablation_root: Path,
    query_plan: Path,
    repo_filters: list[str] | None,
    default_top_k: int,
    out_path: Path | None,
    md_path: Path | None,
    timeout: float,
    mcp_timeout: float,
    include_categories: set[str] | None = None,
) -> dict[str, Any]:
    reposet = set(repo_filters) if repo_filters else None
    categoryset = set(include_categories) if include_categories else None

    tasks, schemas = _load_query_plan(query_plan, reposet, default_top_k, categoryset)
    results: list[dict[str, Any]] = []
    summary: dict[str, Any] = {
        "total_tasks": 0,
        "completed": 0,
        "by_category": {},
        "by_baseline": {
            "codeatlas": {"ok": 0, "error": 0, "unavailable": 0},
            "codeatlas_compact": {"ok": 0, "error": 0, "unavailable": 0},
            "codeatlas_related": {"ok": 0, "error": 0, "unavailable": 0},
            "codeatlas_related_compact": {"ok": 0, "error": 0, "unavailable": 0},
            "rg_read": {"ok": 0, "error": 0, "unavailable": 0},
            "rg_terms": {"ok": 0, "error": 0, "unavailable": 0},
            "full_context": {"ok": 0, "error": 0, "unavailable": 0},
            "mcp_code_graph": {"ok": 0, "error": 0, "unavailable": 0},
            "codegraphcontext": {"ok": 0, "error": 0, "unavailable": 0},
        },
        "schema_used": schemas,
        "repo_count": 0,
        "unavailable_repos": [],
    }

    by_repo_tasks: dict[str, list[dict[str, Any]]] = {}
    for task in tasks:
        by_repo_tasks.setdefault(task["repo"], []).append(task)

    for repo_name, repo_tasks in by_repo_tasks.items():
        repo_root = ablation_root / repo_name
        if not repo_root.is_dir():
            summary.setdefault("missing_repos", []).append(str(repo_root))
            continue

        summary["repo_count"] += 1
        repo_files = _repo_file_set(repo_root)

        # Build/update index once for the repo before search baselines.
        map_result = _run_codeatlas_map(repo_root, timeout=timeout)

        for task in repo_tasks:
            result_item: dict[str, Any] = {
                "repo": repo_name,
                "task_id": task["id"],
                "category": task["category"],
                "mode": task.get("mode") or "search",
                "query": task["query"],
                "query_top_k": int(task["top_k"]),
                "content_types": task["content_types"],
                "seed_path": task.get("seed_path") or "",
                "seed_line": int(task.get("seed_line") or 0),
                "relation_type": task.get("relation_type") or "",
                "sota": task.get("sota") or {},
                "map_stage": {
                    "status": map_result.status,
                    "elapsed_ms": map_result.elapsed_ms,
                    "error": map_result.error,
                },
                "baselines": {},
            }

            top_k = _coerce_int(task.get("top_k"), default_top_k)
            expected_patterns = task.get("expected_patterns") or []
            codeatlas_hits: list[dict[str, Any]] = []

            for baseline_name in task["baseline_preference"]:
                br = _run_baseline(
                    baseline_name,
                    repo_root=repo_root,
                    query=task["query"],
                    top_k=top_k,
                    content_types=task["content_types"],
                    sota=task.get("sota") or {},
                    seed_path=task.get("seed_path") or None,
                    seed_line=int(task.get("seed_line") or 0) or None,
                    timeout=timeout,
                    mcp_timeout=mcp_timeout,
                )

                score_top_k = len(br.hits or []) if baseline_name == "full_context" else top_k
                score = _compute_hit_scores(br.hits or [], expected_patterns, repo_files, score_top_k)
                br.precision_at_k = score["precision_at_k"]
                br.recall_at_k = score["recall_at_k"]
                br.first_relevant_rank = score["first_relevant_rank"]

                overlap_payload = None
                if baseline_name != "codeatlas" and codeatlas_hits:
                    overlap_payload = _top_k_overlap(codeatlas_hits, br.hits or [], top_k)
                elif baseline_name == "codeatlas":
                    codeatlas_hits = br.hits or []

                br.overlap_with_codeatlas = overlap_payload

                summary_key = baseline_name
                if summary_key not in summary["by_baseline"]:
                    summary["by_baseline"][summary_key] = {"ok": 0, "error": 0, "unavailable": 0}
                if br.status not in summary["by_baseline"][summary_key]:
                    summary["by_baseline"][summary_key][br.status] = 0
                summary["by_baseline"][summary_key][br.status] += 1

                br_payload = {
                    "status": br.status,
                    "elapsed_ms": br.elapsed_ms,
                    "result_count": br.result_count,
                    "estimated_tokens": br.estimated_tokens,
                    "precision_at_k": br.precision_at_k,
                    "recall_at_k": br.recall_at_k,
                    "first_relevant_rank": br.first_relevant_rank,
                    "overlap": score["overlap_paths"],
                    "relevant_patterns": score["relevant_paths_count"],
                }
                if br.overlap_with_codeatlas is not None:
                    br_payload["top_k_overlap"] = br.overlap_with_codeatlas
                if br.error:
                    br_payload["error"] = br.error
                if br.hits:
                    br_payload["hits"] = [
                        {
                            "file_path": _normalize_hit_path(hit),
                            "start_line": int(hit.get("start_line", 0) or 0),
                            "end_line": int(hit.get("end_line", 0) or 0),
                        }
                        for hit in br.hits
                    ]

                result_item["baselines"][baseline_name] = br_payload

            result_item["map_stage"] = {
                "status": map_result.status,
                "elapsed_ms": map_result.elapsed_ms,
                "error": map_result.error,
            }
            results.append(result_item)

            summary["total_tasks"] += 1
            summary["by_category"][task["category"]] = summary["by_category"].get(task["category"], 0) + 1

            if all(not b.get("status") == "error" for b in result_item["baselines"].values()):
                summary["completed"] += 1

    payload = {
        "schema_version": 1,
        "generated_at": _utcnow_iso(),
        "status": "ok",
        "summary": summary,
        "results": results,
    }

    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if md_path:
        _write_markdown(md_path, payload)

    return payload


def _write_markdown(path: Path, payload: dict[str, Any]) -> None:
    lines: list[str] = []
    lines.append("# CodeAtlas Ablation Benchmark")
    lines.append("")
    lines.append(f"Generated at: {payload['generated_at']}")
    lines.append("")

    summary = payload.get("summary", {})
    lines.append(f"- total tasks: {summary.get('total_tasks', 0)}")
    lines.append(f"- completed: {summary.get('completed', 0)}")
    lines.append("")

    lines.append("## Baseline Coverage")
    lines.append("")
    for baseline, buckets in (summary.get("by_baseline", {}) or {}).items():
        counts = ", ".join(f"{k}:{v}" for k, v in sorted(buckets.items()))
        lines.append(f"- {baseline}: {counts}")
    lines.append("")

    lines.append("## Results")
    for item in payload.get("results", []):
        lines.append(
            f"- {item.get('repo', '')} | {item.get('category', '')} | {item.get('task_id', '')} | {item.get('query', '')}"
        )
        baselines = item.get("baselines", {})
        for name, detail in baselines.items():
            status = detail.get("status", "")
            elapsed = detail.get("elapsed_ms", 0)
            precision = detail.get("precision_at_k")
            recall = detail.get("recall_at_k")
            lines.append(f"  - {name}: {status}, elapsed={elapsed}ms, precision@k={precision}, recall@k={recall}")
    lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ablation benchmark across CodeAtlas and SOTA baselines")
    parser.add_argument("--ablation-root", required=True)
    parser.add_argument("--query-plan", required=True)
    parser.add_argument("--repo", action="append", help="Run only specific repo(s).")
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K, help="Top-k for search-based baselines")
    parser.add_argument("--out", default=None, help="Output JSON report path")
    parser.add_argument("--md", default=None, help="Optional markdown report path")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Timeout for local command baselines")
    parser.add_argument("--mcp-timeout", type=float, default=DEFAULT_MCP_TIMEOUT, help="Timeout for MCP baselines")
    parser.add_argument(
        "--category",
        action="append",
        choices=["codemap", "coderesearch", "codediff", "general", "natural_language", "find_related", "patch_localization"],
        help="Filter by task category",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    ablation_root = Path(args.ablation_root).expanduser().resolve()
    if not ablation_root.is_dir():
        raise SystemExit(f"ablation root does not exist: {ablation_root}")

    query_plan = Path(args.query_plan).expanduser().resolve()
    if not query_plan.exists():
        raise SystemExit(f"query plan does not exist: {query_plan}")

    out_path = Path(args.out).expanduser().resolve() if args.out else None
    md_path = Path(args.md).expanduser().resolve() if args.md else None

    payload = run_ablation(
        ablation_root=ablation_root,
        query_plan=query_plan,
        repo_filters=args.repo,
        default_top_k=args.top_k,
        out_path=out_path,
        md_path=md_path,
        timeout=args.timeout,
        mcp_timeout=args.mcp_timeout,
        include_categories=set(args.category) if args.category else None,
    )

    print(json.dumps({
        "status": payload.get("status"),
        "total": payload.get("summary", {}).get("total_tasks", 0),
        "completed": payload.get("summary", {}).get("completed", 0),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
