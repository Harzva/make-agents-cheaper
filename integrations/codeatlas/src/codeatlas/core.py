"""Core search logic used by CLI, MCP tools, and agent prompts."""

from __future__ import annotations

import fnmatch
import os
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Iterable, List, Sequence, Set, Tuple


class ContentType(str, Enum):
    CODE = "code"
    DOCS = "docs"
    CONFIG = "config"
    ALL = "all"


@dataclass
class SearchHit:
    file_path: str
    start_line: int
    end_line: int
    score: float
    chunk: str
    query: str
    content_type: ContentType


def _read_patterns(path: Path) -> List[Tuple[str, bool]]:
    if not path.exists():
        return []

    patterns: List[Tuple[str, bool]] = []
    for line in path.read_text(errors="ignore").splitlines():
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        negated = raw.startswith("!")
        pattern = raw[1:] if negated else raw
        patterns.append((pattern, negated))
    return patterns


def _load_ignore_rules(repo_root: Path) -> List[Tuple[Path, str, bool]]:
    root = repo_root.resolve()
    rules: List[Tuple[Path, str, bool]] = []

    for current_dir, _, _ in os.walk(root):
        current = Path(current_dir)
        for ignore_name in (".gitignore", ".codeatlasignore", ".sembleignore"):
            ignore_path = current / ignore_name
            for pattern, negated in _read_patterns(ignore_path):
                rules.append((current, pattern, negated))
    return rules


def _split_words(text: str) -> List[str]:
    return [token.lower() for token in re.findall(r"[A-Za-z0-9_]+", text)]


def _classify(path: Path) -> ContentType:
    ext = path.suffix.lower()
    doc_exts = {
        ".md",
        ".markdown",
        ".rst",
        ".txt",
        ".text",
        ".tex",
    }
    config_exts = {
        ".json",
        ".toml",
        ".yaml",
        ".yml",
        ".ini",
        ".cfg",
        ".env",
    }
    if ext in doc_exts:
        return ContentType.DOCS
    if ext in config_exts:
        return ContentType.CONFIG
    return ContentType.CODE


def _is_ignored(path: Path, repo_root: Path, rules: List[Tuple[Path, str, bool]]) -> bool:
    name = path.name
    default_ignored_dirs = {
        ".git",
        ".codeatlas",
        "__pycache__",
        "node_modules",
        ".venv",
        "dist",
        "build",
        "vendor",
    }
    if any(part in default_ignored_dirs for part in path.relative_to(repo_root).parts):
        return True

    ignored = False
    for base, raw_pattern, negated in rules:
        if not path.is_relative_to(base):
            continue

        base_rel = path.relative_to(base).as_posix()
        if raw_pattern.startswith("/"):
            pattern = raw_pattern[1:]
            relative = base_rel
        else:
            pattern = raw_pattern
            relative = base_rel

        is_dir_pattern = pattern.endswith("/")
        if is_dir_pattern:
            pattern = pattern.rstrip("/")
        candidate = relative
        if is_dir_pattern and relative == pattern:
            matched = True
        elif is_dir_pattern and relative.startswith(pattern + "/"):
            matched = True
        elif "/" not in pattern:
            if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(relative.split("/")[-1], pattern):
                matched = True
            else:
                matched = False
        else:
            matched = fnmatch.fnmatch(relative, pattern) or fnmatch.fnmatch(candidate, pattern)

        if matched:
            ignored = not negated

    return ignored


def _resolve_root(repo: str) -> Path:
    return Path(repo).expanduser().resolve()


def _normalize_content_types(values: Sequence[str] | Sequence[ContentType] | None) -> List[ContentType]:
    normalized: List[ContentType] = []
    if not values:
        return [ContentType.CODE]

    for raw in values:
        name = raw.value if isinstance(raw, ContentType) else str(raw)
        if name == ContentType.ALL.value:
            return [ContentType.ALL]
        normalized.append(ContentType(name))
    return normalized


def _iter_indexable_files(
    repo_root: Path,
    content_types: Sequence[ContentType],
    max_file_bytes: int = 2_000_000,
) -> Iterable[Path]:
    rules = _load_ignore_rules(repo_root)
    for current_dir, dirs, files in os.walk(repo_root):
        current_path = Path(current_dir)

        for child in list(dirs):
            candidate = current_path / child
            if _is_ignored(candidate, repo_root, rules):
                dirs.remove(child)

        for file_name in files:
            candidate = current_path / file_name
            if _is_ignored(candidate, repo_root, rules):
                continue
            if candidate.is_symlink():
                continue

            ctype = _classify(candidate)
            if ctype not in content_types and ContentType.ALL not in content_types:
                continue

            try:
                if candidate.stat().st_size > max_file_bytes:
                    continue
            except OSError:
                continue

            yield candidate


def _read_text_or_none(path: Path) -> str | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in data[:200]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return data.decode("latin1", errors="ignore")
        except Exception:
            return None


def _collect_matches(lines: List[str], query: str) -> List[int]:
    query_lower = query.lower()
    tokens = [token.lower() for token in _split_words(query) if len(token) > 1]
    indices: Set[int] = set()

    for idx, line in enumerate(lines):
        candidate = line.lower()
        if query_lower and query_lower in candidate:
            indices.add(idx)
            continue
        if any(token in candidate for token in tokens):
            indices.add(idx)

    return sorted(indices)


def _format_chunk(lines: List[str], start: int, end: int) -> str:
    start = max(0, start)
    end = min(len(lines) - 1, end)
    return "".join(f"{idx + 1:>5}: {line}" for idx, line in enumerate(lines[start : end + 1], start))


def _build_query_set(query: str) -> Set[str]:
    return set(_split_words(query))


def _score_chunk(text: str, query_set: Set[str]) -> float:
    words = set(_split_words(text))
    if not words or not query_set:
        return 0.0
    return len(words.intersection(query_set)) / max(len(query_set), 1)


def _content_allowed(path: Path, content_types: Sequence[ContentType]) -> bool:
    ctype = _classify(path)
    return ContentType.ALL in content_types or ctype in content_types


def _find_focus_line(lines: List[str], terms: Set[str]) -> int:
    if terms:
        for idx, line in enumerate(lines):
            words = set(_split_words(line))
            if words.intersection(terms):
                return idx
    for idx, line in enumerate(lines):
        if line.strip():
            return idx
    return 0


def _hit_from_file(
    repo_root: Path,
    rel_path: str,
    query: str,
    terms: Set[str],
    content_types: Sequence[ContentType],
    score: float,
) -> SearchHit | None:
    path = repo_root / rel_path
    if not path.exists() or not path.is_file():
        return None
    if not _content_allowed(path, content_types):
        return None

    source = _read_text_or_none(path)
    if source is None:
        return None
    lines = source.splitlines(keepends=True)
    if not lines:
        return None

    idx = _find_focus_line(lines, terms)
    start = max(0, idx - 6)
    end = min(len(lines) - 1, idx + 6)
    return SearchHit(
        file_path=rel_path,
        start_line=start + 1,
        end_line=end + 1,
        score=score,
        chunk=_format_chunk(lines, start, end),
        query=query,
        content_type=_classify(path),
    )


def _split_imported_names(raw_names: str) -> List[str]:
    names: List[str] = []
    cleaned = raw_names.replace("(", " ").replace(")", " ")
    for item in cleaned.split(","):
        name = item.strip().split(" as ", 1)[0].strip()
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
            names.append(name)
    return names


def _relative_import_targets(target_rel: Path, anchor: str, repo_root: Path) -> dict[str, Set[str]]:
    """Map directly imported relative module files to imported symbols."""
    out: dict[str, Set[str]] = {}
    base = target_rel.parent
    for line in anchor.splitlines():
        match = re.match(r"\s*from\s+(\.+[A-Za-z0-9_.]*)\s+import\s+(.+)", line)
        if not match:
            continue
        raw_module, raw_names = match.groups()
        dot_count = len(raw_module) - len(raw_module.lstrip("."))
        module_tail = raw_module[dot_count:]
        package_base = base
        for _ in range(max(0, dot_count - 1)):
            package_base = package_base.parent
        module_parts = [part for part in module_tail.split(".") if part]
        module_path = package_base.joinpath(*module_parts) if module_parts else package_base
        candidates = [module_path.with_suffix(".py"), module_path / "__init__.py"]
        for candidate in candidates:
            if (repo_root / candidate).exists():
                rel = candidate.as_posix()
                out.setdefault(rel, set()).update(_split_imported_names(raw_names))
                break
    return out


def _relation_direct_hits(
    repo_root: Path,
    target_rel: Path,
    anchor: str,
    query: str,
    content_types: Sequence[ContentType],
) -> list[SearchHit]:
    terms = set(_split_words(anchor))
    direct: list[SearchHit] = []

    imported_targets = _relative_import_targets(target_rel, anchor, repo_root)
    for rel_path, names in imported_targets.items():
        hit = _hit_from_file(repo_root, rel_path, query, terms | set(names), content_types, 4.0)
        if hit is not None:
            direct.append(hit)

    # Test companions are a deterministic relation for code files. Keep this
    # simple and local: if a test mentions an anchor symbol, include it.
    if target_rel.suffix == ".py" and "tests" not in target_rel.parts:
        test_terms = {term for term in terms if "_" in term or len(term) >= 5}
        tests_dir = repo_root / "tests"
        if tests_dir.exists():
            for test_file in sorted(tests_dir.rglob("test_*.py")):
                rel = test_file.relative_to(repo_root).as_posix()
                source = _read_text_or_none(test_file) or ""
                if test_terms and set(_split_words(source)).intersection(test_terms):
                    hit = _hit_from_file(repo_root, rel, query, test_terms, content_types, 2.5)
                    if hit is not None:
                        direct.append(hit)

    return direct


def _relation_boost(target_rel: Path, hit: SearchHit, anchor_terms: Set[str], imported_targets: dict[str, Set[str]]) -> float:
    hit_path = Path(hit.file_path)
    hit_words = set(_split_words(hit.chunk))
    boost = 0.0

    if hit.file_path in imported_targets:
        boost += 3.0
        if hit_words.intersection(imported_targets[hit.file_path]):
            boost += 1.0

    if target_rel.name == "__init__.py" and hit_path.suffix == ".py" and hit_path.name != "__init__.py":
        boost += 0.8

    if "tests" in hit_path.parts and hit_words.intersection(anchor_terms):
        boost += 1.8

    if hit.content_type in {ContentType.DOCS, ContentType.CONFIG} and hit_words.intersection(anchor_terms):
        boost += 0.7

    return boost


def _search_in_text_index(repo_root: Path, query: str, normalized: List[ContentType], top_k: int) -> List[SearchHit]:
    query_set = _build_query_set(query)
    hits: List[SearchHit] = []
    for path in _iter_indexable_files(repo_root, normalized):
        source = _read_text_or_none(path)
        if source is None:
            continue
        lines = source.splitlines(keepends=True)
        if not lines:
            continue

        for idx in _collect_matches(lines, query):
            start = max(0, idx - 6)
            end = min(len(lines) - 1, idx + 6)
            chunk = "".join(lines[start : end + 1])
            score = _score_chunk(chunk, query_set)
            hits.append(
                SearchHit(
                    file_path=str(path.resolve().relative_to(repo_root)),
                    start_line=start + 1,
                    end_line=end + 1,
                    score=score + float(query.lower() in chunk.lower()),
                    chunk=chunk,
                    query=query,
                    content_type=_classify(path),
                )
            )

    hits.sort(key=lambda item: item.score, reverse=True)
    unique_hits = []
    seen = set()
    for hit in hits:
        marker = (hit.file_path, hit.start_line, hit.end_line)
        if marker in seen:
            continue
        seen.add(marker)
        unique_hits.append(hit)
    return unique_hits[:top_k]


def search_in_repo(
    query: str,
    repo: str = ".",
    top_k: int = 5,
    content_types: Sequence[str] | Sequence[ContentType] | None = None,
) -> List[SearchHit]:
    repo_root = _resolve_root(repo)
    if not repo_root.is_dir():
        raise FileNotFoundError(f"repository not found: {repo}")

    normalized = _normalize_content_types(content_types)
    query = query.strip()
    if not query:
        return []

    # Prefer prebuilt cache, then fall back to direct scan.
    try:
        from .map import load_cache, search_from_cache

        cached = load_cache(repo_root)
        if cached:
            cached_hits = search_from_cache(
                cache_payload=cached,
                query=query,
                top_k=top_k,
                content_types=normalized,
            )
            if cached_hits:
                return cached_hits
    except Exception:
        # Keep search usable even when map cache is unavailable.
        cached = None

    return _search_in_text_index(repo_root, query, normalized, top_k)


def find_related(
    file_path: str,
    line: int,
    repo: str = ".",
    top_k: int = 5,
    content_types: Sequence[str] | Sequence[ContentType] | None = None,
) -> List[SearchHit]:
    repo_root = _resolve_root(repo)
    if not repo_root.is_dir():
        raise FileNotFoundError(f"repository not found: {repo}")

    target = Path(file_path)
    if not target.is_absolute():
        target = repo_root / target
    if not target.exists():
        raise FileNotFoundError(f"target file not found: {file_path}")

    target_text = _read_text_or_none(target)
    if target_text is None:
        raise RuntimeError(f"target file cannot be decoded: {file_path}")

    target_lines = target_text.splitlines(keepends=True)
    line_index = max(1, min(len(target_lines), line)) - 1
    start = max(0, line_index - 6)
    end = min(len(target_lines) - 1, line_index + 6)
    anchor = "".join(target_lines[start : end + 1])
    anchor_set = _build_query_set(anchor)
    if not anchor_set:
        raise RuntimeError("target chunk has no analyzable text")

    query = _format_chunk(target_lines, start, end).strip()
    normalized = _normalize_content_types(content_types)
    target_rel = target.relative_to(repo_root)

    candidates = search_in_repo(query, repo=repo_root, top_k=max(top_k * 5, 20), content_types=normalized)
    out: List[SearchHit] = []
    imported_targets = _relative_import_targets(target_rel, anchor, repo_root)
    direct_hits = _relation_direct_hits(repo_root, target_rel, anchor, query, normalized)
    seen: set[tuple[str, int, int]] = set()
    for hit in [*direct_hits, *candidates]:
        marker = (hit.file_path, hit.start_line, hit.end_line)
        if marker in seen:
            continue
        seen.add(marker)
        if Path(hit.file_path) == target_rel:
            if hit.start_line <= line <= hit.end_line:
                continue
        score = _score_chunk(hit.chunk, anchor_set)
        hit.score = score + _relation_boost(target_rel, hit, anchor_set, imported_targets)
        out.append(hit)
    out.sort(key=lambda item: (-item.score, item.file_path, item.start_line))
    unique_by_file: List[SearchHit] = []
    seen_files: set[str] = set()
    for hit in out:
        if hit.file_path in seen_files:
            continue
        seen_files.add(hit.file_path)
        unique_by_file.append(hit)
    return unique_by_file[:top_k]

# warmup
# rust warmup touch
