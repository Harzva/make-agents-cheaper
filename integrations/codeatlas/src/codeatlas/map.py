"""Map cache utilities for CodeAtlas.

The module keeps a compact repository index in `.codeatlas/cache/map.json` so that
search can avoid full-text rescans and return stable, low-noise results.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from .core import (
    ContentType,
    SearchHit,
    _classify,
    _iter_indexable_files,
    _read_text_or_none,
    _score_chunk,
    _format_chunk,
    _split_words,
)


SCHEMA_VERSION = 1
DEFAULT_MAX_FILE_BYTES = 2_000_000
CACHE_DIR = Path(".codeatlas/cache")
CACHE_FILE = "map.json"
CACHE_VERSION_KEY = "schema_version"
DEFAULT_WORKERS = max(1, min(8, (os.cpu_count() or 4)))

_SYMBOL_RE = re.compile(r"^\s*(?:(async)\s+)?(def|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b.*", re.IGNORECASE)
_WORD_RE = re.compile(r"[A-Za-z0-9_]+")


@dataclass
class RepoMapBuildResult:
    """Return payload from ``build_repo_map``."""

    cache_path: Path
    file_count: int
    symbol_count: int
    stale_files: List[str]
    elapsed_ms: int


def _cache_file(repo_root: Path) -> Path:
    return repo_root / CACHE_DIR / CACHE_FILE


def _normalize_content_types(values: Sequence[ContentType] | None) -> List[str]:
    if not values:
        return [ContentType.CODE.value, ContentType.DOCS.value, ContentType.CONFIG.value]
    normalized = []
    for value in values:
        if isinstance(value, ContentType):
            normalized.append(value.value)
        else:
            normalized.append(str(value))
    if not normalized:
        return [ContentType.CODE.value, ContentType.DOCS.value, ContentType.CONFIG.value]
    return normalized


def _tokenize_for_cache(text: str) -> List[str]:
    return [token.lower() for token in _WORD_RE.findall(text)]


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1 << 16)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _build_chunks(lines: List[str]) -> List[dict]:
    chunks: List[dict] = []
    if not lines:
        return chunks
    chunk_size = 48
    for idx in range(0, len(lines), chunk_size):
        chunk_lines = lines[idx : idx + chunk_size]
        chunk_text = "".join(chunk_lines).strip()
        if not chunk_text:
            continue
        tokens = _tokenize_for_cache(chunk_text)
        chunks.append(
            {
                "start_line": idx + 1,
                "end_line": idx + len(chunk_lines),
                "tokens": [token for token, _ in Counter(tokens).most_common(12)],
                "text": chunk_text[:800],
            }
        )
    return chunks


def build_symbol_hints(text: str) -> List[dict]:
    symbols: List[dict] = []
    if not text:
        return symbols
    for line_no, line in enumerate(text.splitlines(), start=1):
        match = _SYMBOL_RE.match(line)
        if not match:
            continue
        _, kind, name = match.groups()
        symbols.append(
            {
                "name": name,
                "kind": "function" if kind == "def" else "class",
                "file": "",
                "start_line": line_no,
                "end_line": line_no,
                "signature": line.strip(),
            }
        )
    return symbols


def build_file_entry(
    file_path: Path,
    repo_root: Path,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
) -> dict:
    stat = file_path.stat()
    if stat.st_size > max_file_bytes:
        raise ValueError(f"file too large: {file_path}")

    text = _read_text_or_none(file_path) or ""
    lines = text.splitlines(keepends=True)

    tokens = _tokenize_for_cache(text)
    top_tokens = [token for token, _ in Counter(tokens).most_common(16)]
    chunks = _build_chunks(lines)
    symbols = build_symbol_hints(text)
    for item in symbols:
        item["file"] = str(file_path.relative_to(repo_root).as_posix())

    return {
        "path": str(file_path.relative_to(repo_root).as_posix()),
        "sha256": _file_sha256(file_path),
        "mtime_ns": stat.st_mtime_ns,
        "size": stat.st_size,
        "lines": len(lines),
        "content_type": _classify(file_path).value,
        "top_tokens": top_tokens,
        "chunks": chunks,
        "symbols": symbols,
    }


def _build_inverted_index(file_entries: List[dict]) -> Dict[str, List[str]]:
    index: Dict[str, List[str]] = defaultdict(list)
    for entry in file_entries:
        path = entry["path"]
        for token in entry.get("top_tokens", []):
            if path not in index[token]:
                index[token].append(path)
        for chunk in entry.get("chunks", []):
            for token in chunk.get("tokens", []):
                if path not in index[token]:
                    index[token].append(path)
        for symbol in entry.get("symbols", []):
            sym_name = symbol.get("name", "").lower()
            if sym_name and path not in index[sym_name]:
                index[sym_name].append(path)
    return dict(index)


def _collect_all_symbol_hits(file_entries: List[dict], query_tokens: Iterable[str]) -> Dict[str, List[dict]]:
    by_file: Dict[str, List[dict]] = defaultdict(list)
    qset = set(query_tokens)
    for entry in file_entries:
        for symbol in entry.get("symbols", []):
            for token in _tokenize_for_cache(symbol.get("signature", "")):
                if token in qset:
                    by_file[entry["path"]].append(symbol)
                    break
    return by_file


def _repo_fingerprint(repo_root: Path) -> str:
    try:
        head = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if head:
            return f"git:{head}"
    except Exception:
        pass

    # Fallback for non-git repositories: use size/mtime fingerprint of indexed files.
    parts = []
    for file_path in _iter_indexable_files(repo_root, [ContentType.CODE, ContentType.DOCS, ContentType.CONFIG]):
        try:
            stat = file_path.stat()
            rel = str(file_path.relative_to(repo_root).as_posix())
            parts.append(f"{rel}:{stat.st_mtime_ns}:{stat.st_size}")
        except OSError:
            continue
    parts.sort()
    return f"fs:{hashlib.sha256('\\n'.join(parts).encode('utf-8')).hexdigest()[:28]}"


def load_cache(repo_root: Path, *, skip_stale: bool = False) -> dict | None:
    cache_path = _cache_file(repo_root)
    if not cache_path.exists():
        return None
    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None

    if not isinstance(payload, dict):
        return None
    if payload.get(CACHE_VERSION_KEY) != SCHEMA_VERSION:
        return None
    if payload.get("repo_root") != str(repo_root.resolve()):
        return None
    if skip_stale:
        return payload

    current_fingerprint = _repo_fingerprint(repo_root)
    payload["stale"] = payload.get("repo_fingerprint") != current_fingerprint or bool(payload.get("stale"))
    return payload


def save_cache(repo_root: Path, payload: dict) -> None:
    cache_path = _cache_file(repo_root)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def invalidate_cache(repo_root: Path) -> None:
    cache_path = _cache_file(repo_root)
    if cache_path.exists():
        try:
            cache_path.unlink()
        except OSError:
            pass


def _resolve_worker_count(requested: int | None, file_count: int) -> int:
    if requested is not None and requested > 0:
        return requested
    env_workers = os.getenv("CODEATLAS_MAP_WORKERS")
    if env_workers:
        try:
            parsed = int(env_workers)
            if parsed > 0:
                return parsed
        except ValueError:
            pass
    return min(DEFAULT_WORKERS, max(1, file_count))


def build_repo_map(
    repo: str,
    *,
    rebuild: bool = False,
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    workers: int | None = None,
) -> RepoMapBuildResult:
    repo_root = Path(repo).expanduser().resolve()
    if not repo_root.is_dir():
        raise FileNotFoundError(f"repository not found: {repo}")

    start = time.perf_counter()
    cache_path = _cache_file(repo_root)

    existing = load_cache(repo_root, skip_stale=True) or {}
    existing_files: Dict[str, dict] = {
        item.get("path", ""): item for item in existing.get("files", []) if isinstance(item, dict) and item.get("path")
    }

    content_filter = [ContentType.CODE, ContentType.DOCS, ContentType.CONFIG]
    all_files: List[dict] = []
    all_symbols: List[dict] = []
    stale_files: List[str] = []
    pending_files: List[Path] = []

    current_files: set[str] = set()
    for file_path in _iter_indexable_files(repo_root, content_filter, max_file_bytes=max_file_bytes):
        try:
            rel = str(file_path.relative_to(repo_root).as_posix())
        except ValueError:
            continue
        current_files.add(rel)
        try:
            stat = file_path.stat()
        except OSError:
            continue

        existing_entry = existing_files.get(rel)
        if (
            not rebuild
            and existing_entry
            and existing_entry.get("size") == stat.st_size
            and existing_entry.get("mtime_ns") == stat.st_mtime_ns
        ):
            all_files.append(existing_entry)
            for symbol in existing_entry.get("symbols", []):
                all_symbols.append(symbol)
            continue
        pending_files.append(file_path)

    worker_count = _resolve_worker_count(workers, len(pending_files))
    if worker_count > 1 and pending_files:
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            future_to_file = {
                executor.submit(build_file_entry, file_path, repo_root, max_file_bytes=max_file_bytes): file_path
                for file_path in pending_files
            }
            for future in as_completed(future_to_file):
                try:
                    entry = future.result()
                except ValueError:
                    continue
                except Exception:
                    continue
                all_files.append(entry)
                for symbol in entry.get("symbols", []):
                    all_symbols.append(symbol)
    else:
        for file_path in pending_files:
            try:
                entry = build_file_entry(file_path, repo_root, max_file_bytes=max_file_bytes)
            except ValueError:
                continue
            except Exception:
                continue
            all_files.append(entry)
            for symbol in entry.get("symbols", []):
                all_symbols.append(symbol)

    if not rebuild:
        for prev_path in existing_files:
            if prev_path not in current_files:
                stale_files.append(prev_path)

    # Stable ordering improves deterministic cache and diff results.
    all_files.sort(key=lambda item: item.get("path", ""))
    all_symbols.sort(
        key=lambda item: (
            str(item.get("file", "")),
            int(item.get("start_line", 0)),
            str(item.get("name", "")),
        )
    )

    content_types = sorted(
        {item.get("content_type") for item in all_files if isinstance(item, dict) and item.get("content_type")}
    )
    payload = {
        CACHE_VERSION_KEY: SCHEMA_VERSION,
        "generated_at": int(time.time() * 1000),
        "repo_root": str(repo_root),
        "repo_fingerprint": _repo_fingerprint(repo_root),
        "files": all_files,
        "symbols": all_symbols,
        "inverted_index": _build_inverted_index(all_files),
        "content_types": content_types,
        "stale": bool(stale_files),
        "stale_files": stale_files,
    }

    save_cache(repo_root, payload)
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    return RepoMapBuildResult(cache_path, len(all_files), len(all_symbols), stale_files, elapsed_ms)


def search_from_cache(
    cache_payload: dict,
    query: str,
    top_k: int = 5,
    content_types: Sequence[ContentType] | Sequence[str] | None = None,
) -> List[SearchHit]:
    normalized = _normalize_content_types([item.value if isinstance(item, ContentType) else item for item in content_types]) if content_types else _normalize_content_types(None)
    if not query or not cache_payload:
        return []

    files = cache_payload.get("files", [])
    symbols = cache_payload.get("symbols", [])
    index = cache_payload.get("inverted_index", {})
    file_map = {item.get("path"): item for item in files if isinstance(item, dict) and item.get("path")}

    query_set = set(_tokenize_for_cache(query))
    candidates: set[str] = set()
    for token in query_set:
        for rel_path in index.get(token, []):
            candidates.add(rel_path)

    if not candidates:
        candidates = set(file_map.keys())

    if ContentType.ALL.value not in normalized:
        allowed = set(normalized)
        candidates = {
            rel for rel in candidates
            if file_map.get(rel, {}).get("content_type") in allowed
        }

    symbol_map = _collect_all_symbol_hits(files, query_set)
    hits: List[SearchHit] = []
    qset = query_set
    for rel_path in sorted(candidates):
        entry = file_map.get(rel_path)
        if not entry:
            continue
        if not isinstance(entry, dict):
            continue
        file_tokens = set(entry.get("top_tokens", []))
        base_score = len(file_tokens.intersection(qset))
        chunks = entry.get("chunks", []) or []
        best_chunk = None
        best_score = 0.0
        for chunk in chunks:
            chunk_tokens = set(chunk.get("tokens", []))
            score = _score_chunk(" ".join(sorted(chunk_tokens)), qset)
            if score > best_score:
                best_score = score
                best_chunk = chunk

        symbol_bonus = len(symbol_map.get(rel_path, [])) * 0.1
        final_score = float(base_score) + best_score + symbol_bonus
        if not best_chunk or final_score <= 0:
            continue

        hits.append(
            SearchHit(
                file_path=rel_path,
                start_line=int(best_chunk.get("start_line", 1)),
                end_line=int(best_chunk.get("end_line", best_chunk.get("start_line", 1))),
                score=final_score,
                chunk=_format_chunk(
                    best_chunk.get("text", "").splitlines(keepends=True),
                    int(best_chunk.get("start_line", 1)) - 1,
                    int(best_chunk.get("start_line", 1)) + len(best_chunk.get("text", "").splitlines(keepends=True)) - 2,
                ),
                query=query,
                content_type=ContentType(entry.get("content_type", ContentType.CODE.value)),
            )
        )

    hits.sort(key=lambda item: item.score, reverse=True)
    return hits[:top_k]
