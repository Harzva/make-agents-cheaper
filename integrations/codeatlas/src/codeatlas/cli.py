"""CodeAtlas unified entry point."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from .agents import write_agent
from .core import ContentType, find_related, search_in_repo
from .map import build_repo_map, load_cache
from .diff import compute_git_change_set, render_diff_summary
from .mcp_server import run_mcp_server

CLI_SCHEMA_VERSION = 1


def _normalize_content_types(values) -> list[str]:
    normalized: list[str] = []
    for raw in values:
        normalized.append(str(raw))
    return sorted(dict.fromkeys(normalized))


def _cli_error_payload(command: str, message: str, *, elapsed_ms: int, code: str = "command_failed") -> dict:
    return {
        "schema_version": CLI_SCHEMA_VERSION,
        "command": command,
        "status": "error",
        "elapsed_ms": int(elapsed_ms),
        "error": {
            "code": code,
            "message": str(message),
        },
    }


def _cli_success_payload(command: str, data: dict, *, elapsed_ms: int) -> dict:
    return {
        "schema_version": CLI_SCHEMA_VERSION,
        "command": command,
        "status": "ok",
        "elapsed_ms": int(elapsed_ms),
        "data": data,
    }


def _serialize_hit(hit) -> dict:
    return {
        "file_path": hit.file_path,
        "start_line": int(hit.start_line),
        "end_line": int(hit.end_line),
        "score": float(hit.score),
        "chunk": hit.chunk,
        "query": hit.query,
        "content_type": str(hit.content_type.value),
    }


def _print_search_hits(hits):
    if not hits:
        print("No matches.")
        return
    for idx, hit in enumerate(hits, start=1):
        print(f"{idx}. {hit.file_path}:{hit.start_line}-{hit.end_line} [{hit.content_type.value}] score={hit.score:.3f}")
        print(hit.chunk.rstrip("\\n"))
        print()


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="codeatlas", description="Token-frugal code map utilities with MCP and sub-agent support.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    search_parser = subparsers.add_parser("search", help="Search a repository by query.")
    search_parser.add_argument("query", help="Query string in natural language or symbol form.")
    search_parser.add_argument("repo", nargs="?", default=".", help="Repository path (default: current dir).")
    search_parser.add_argument("--top-k", type=int, default=6)
    search_parser.add_argument(
        "--content",
        action="append",
        choices=[item.value for item in ContentType],
        default=[ContentType.CODE.value],
        help="Search scope: code, docs, config, or all.",
    )
    search_parser.add_argument("--json", action="store_true", help="Output JSON for script consumption.")

    find_parser = subparsers.add_parser("find-related", help="Find chunks related to a specific file location.")
    find_parser.add_argument("file_path", help="Relative file path for the anchor chunk.")
    find_parser.add_argument("line", type=int, help="Line number in the anchor file.")
    find_parser.add_argument("repo", nargs="?", default=".", help="Repository path (default: current dir).")
    find_parser.add_argument("--top-k", type=int, default=6)
    find_parser.add_argument(
        "--content",
        action="append",
        choices=[item.value for item in ContentType],
        default=[ContentType.CODE.value],
    )
    find_parser.add_argument("--json", action="store_true", help="Output JSON for script consumption.")

    map_parser = subparsers.add_parser("map", help="Build or refresh CodeAtlas map cache.")
    map_parser.add_argument("repo", nargs="?", default=".", help="Repository path (default: current dir).")
    map_parser.add_argument("--rebuild", action="store_true", help="Force full map rebuild.")
    map_parser.add_argument("--json", action="store_true", help="Print JSON map summary.")
    map_parser.add_argument("--max-file-bytes", type=int, default=2_000_000, help="Skip files larger than this threshold.")

    diff_parser = subparsers.add_parser("diff", help="Show repo diff summary with map-aware hints.")
    diff_parser.add_argument("--base", default="HEAD~1", help="Git base ref for diff.")
    diff_parser.add_argument("--cached", action="store_true", help="Use staged diff when computing changes.")
    diff_parser.add_argument("--max-files", type=int, default=None, help="Limit files per change bucket.")
    diff_parser.add_argument(
        "--content",
        action="append",
        choices=[item.value for item in ContentType],
        default=[ContentType.CODE.value],
        help="Search scope for diff suggestions.",
    )
    diff_parser.add_argument("--json", action="store_true", help="Output JSON summary.")
    diff_parser.add_argument("repo", nargs="?", default=".", help="Repository path (default: current dir).")
    diff_parser.add_argument(
        "--top-k",
        type=int,
        default=3,
        help="Maximum suggestion count for each changed file.",
    )

    mcp_parser = subparsers.add_parser("mcp", help="Run CodeAtlas MCP server (stdio transport).")
    mcp_parser.add_argument("--content", action="append", choices=[item.value for item in ContentType], default=[ContentType.CODE.value])
    mcp_parser.add_argument("--host", default="stdio", choices=["stdio"], help="Transport mode.")

    init_parser = subparsers.add_parser("init", help="Generate a CodeAtlas sub-agent file.")
    init_parser.add_argument("--agent", default="claude", choices=["claude", "cursor", "gemini", "opencode", "copilot", "kiro"], help="Target host agent type.")
    init_parser.add_argument("path", nargs="?", default=".", help="Project root (default: current dir).")

    return parser.parse_args(argv)


def _run_search(args) -> int:
    start = time.perf_counter()
    repo_root = Path(args.repo).resolve()
    cache = load_cache(repo_root)
    if not getattr(args, "json", False):
        if not cache:
            print("No map cache found. Tip: run `codeatlas map .` to enable faster, stable results.")
        elif cache.get("stale"):
            print("Map cache is stale. Run `codeatlas map . --rebuild` for freshest results.")

    try:
        hits = search_in_repo(
            query=args.query,
            repo=args.repo,
            top_k=args.top_k,
            content_types=args.content,
        )
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        payload = _cli_error_payload("search", str(exc), elapsed_ms=elapsed_ms, code="search_failed")
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 1
        print(f"error: {payload['error']['message']}")
        return 1

    if getattr(args, "json", False):
        payload = _cli_success_payload(
            "search",
            {
                "query": args.query,
                "repo": str(repo_root),
                "content_types": _normalize_content_types(args.content),
                "top_k": int(args.top_k),
                "result_count": len(hits),
                "map_used": cache is not None and not bool(cache.get("stale")),
                "stale_map": bool(cache.get("stale")) if cache else False,
                "hits": [_serialize_hit(hit) for hit in hits],
            },
            elapsed_ms=int((time.perf_counter() - start) * 1000),
        )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_search_hits(hits)
        if cache is None:
            print("Search result used fallback scan because map was not used.")
    return 0


def _run_find_related(args) -> int:
    start = time.perf_counter()
    hits = find_related(
        file_path=args.file_path,
        line=args.line,
        repo=args.repo,
        top_k=args.top_k,
        content_types=args.content,
    )
    if getattr(args, "json", False):
        payload = _cli_success_payload(
            "find-related",
            {
                "file_path": args.file_path,
                "line": args.line,
                "repo": str(Path(args.repo).resolve()),
                "content_types": _normalize_content_types(args.content),
                "top_k": int(args.top_k),
                "result_count": len(hits),
                "hits": [_serialize_hit(hit) for hit in hits],
            },
            elapsed_ms=int((time.perf_counter() - start) * 1000),
        )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_hits(hits)
    return 0


def _run_map(args) -> int:
    start = time.perf_counter()
    result = build_repo_map(args.repo, rebuild=args.rebuild, max_file_bytes=args.max_file_bytes)
    elapsed_ms = int((time.perf_counter() - start) * 1000)
    cache_path = Path(args.repo).resolve() / ".codeatlas" / "cache" / "map.json"
    payload = _cli_success_payload(
        "map",
        {
            "file_count": result.file_count,
            "symbol_count": result.symbol_count,
            "cache_path": str(cache_path),
            "stale_files": result.stale_files,
            "stale": bool(result.stale_files),
            "repo_root": str(Path(args.repo).resolve()),
        },
        elapsed_ms=result.elapsed_ms if result.elapsed_ms else elapsed_ms,
    )
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print("Map refreshed.")
    print(f"files={result.file_count}")
    print(f"symbols={result.symbol_count}")
    print(f"elapsed_ms={result.elapsed_ms if result.elapsed_ms else elapsed_ms}")
    if result.stale_files:
        print(f"stale_files={len(result.stale_files)}")
        for item in result.stale_files[:20]:
            print(f"  - {item}")
    return 0


def _run_diff(args) -> int:
    try:
        start = time.time()
        change_set = compute_git_change_set(
            repo=args.repo,
            base=args.base,
            cached=args.cached,
            max_files=args.max_files,
        )
        cache = load_cache(Path(args.repo).resolve(), skip_stale=True)
        summary_rows = render_diff_summary(
            change_set,
            repo=args.repo,
            cache_payload=cache,
            content_types=args.content,
            top_k=args.top_k,
            include_suggestions=True,
        )
    except Exception as exc:
        elapsed_ms = int((time.time() - start) * 1000)
        payload = _cli_error_payload("diff", str(exc), elapsed_ms=elapsed_ms, code="diff_failed")
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 1
        print(f"error: {exc}")
        return 1

    if args.json:
        dumped_rows = [
            {
                "status": status,
                "path": path,
                "base_path": base_path,
                "symbols": symbols,
                "suggestions": [_serialize_hit(hit) for hit in suggestions],
            }
            for status, path, base_path, symbols, suggestions in summary_rows
        ]
        dumped = _cli_success_payload(
            "diff",
            {
                "repo": str(Path(args.repo).resolve()),
                "base": args.base,
                "cached": bool(args.cached),
                "content_types": _normalize_content_types(args.content),
                "top_k": int(args.top_k),
                "changes": {k: len(v) for k, v in change_set.items()},
                "rows": dumped_rows,
            },
            elapsed_ms=int((time.time() - start) * 1000),
        )
        print(json.dumps(dumped, ensure_ascii=False, indent=2))
        return 0
    print("=== changed files ===")
    for status, files in change_set.items():
        print(f"{status}: {len(files)}")
        for item in files:
            label = f"{item.path}"
            if item.base_path:
                label = f"{item.base_path} -> {label}"
            print(f"  - {label}")

    print("\n=== map/suggestion ===")
    for status, path, base_path, symbols, suggestions in summary_rows:
        print(f"[{status}] {path}")
        if symbols:
            print(f"  symbols: {', '.join(symbols)}")
        else:
            print("  symbols: (none)")
        if suggestions:
            print("  suggestions:")
            for idx, hit in enumerate(suggestions, start=1):
                print(f"    {idx}. {hit.file_path}:{hit.start_line}-{hit.end_line}")
        else:
            print("  suggestions: (none)")
    if cache and cache.get("stale"):
        print("\nMap cache is stale. Re-run `codeatlas map . --rebuild` for freshest suggestions.")
    return 0


def _run_mcp(args) -> None:
    print("Starting CodeAtlas MCP server (stdio).")
    run_mcp_server(content_types=args.content, host=args.host)


def _run_init(args) -> None:
    path = Path(args.path).resolve()
    target = write_agent(path, args.agent)
    print(f"Wrote sub-agent template: {target}")


def main(argv=None):
    args = _parse_args(argv)
    try:
        if args.command == "search":
            return _run_search(args)
        if args.command == "find-related":
            return _run_find_related(args)
        if args.command == "map":
            return _run_map(args)
        if args.command == "diff":
            return _run_diff(args)
        if args.command == "mcp":
            _run_mcp(args)
            return 0
        if args.command == "init":
            _run_init(args)
            return 0
    except Exception as exc:  # pragma: no cover - fallback
        payload = _cli_error_payload(
            str(getattr(args, "command", "unknown")),
            str(exc),
            elapsed_ms=0,
            code="unexpected_error",
        )
        if args.command in {"search", "find-related", "map", "diff"} and getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return 2
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
