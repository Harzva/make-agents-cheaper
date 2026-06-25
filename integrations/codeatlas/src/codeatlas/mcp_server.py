"""Optional MCP server implementation for `codeatlas mcp`."""

from __future__ import annotations

import asyncio

from .core import ContentType, find_related, search_in_repo


def _normalize_content(values):
    normalized = []
    for value in values:
        if isinstance(value, str):
            normalized.append(ContentType(value))
        else:
            normalized.append(value)
    return normalized


def _render_hits(hits):
    lines = []
    for idx, hit in enumerate(hits, start=1):
        header = f"{idx}. {hit.file_path}:{hit.start_line}-{hit.end_line} ({hit.content_type.value}, score={hit.score:.3f})"
        lines.append(header)
        lines.append(hit.chunk)
        lines.append("")
    return "\n".join(lines) if lines else "No result."


def run_mcp_server(content_types=("code",), host: str = "stdio"):
    try:
        from mcp.server.fastmcp import FastMCP
    except Exception as exc:
        raise RuntimeError(
            "MCP optional dependency is missing. Install with `pip install \"codeatlas[mcp]\"`."
        ) from exc

    server = FastMCP("codeatlas")
    normalized = _normalize_content(content_types)

    @server.tool()
    async def search(query: str, repo: str = ".", top_k: int = 6, content: str = "code") -> str:
        hits = search_in_repo(query, repo=repo, top_k=top_k, content_types=[content])
        return _render_hits(hits)

    @server.tool()
    async def find_related(file_path: str, line: int, repo: str = ".", top_k: int = 6, content: str = "code") -> str:
        hits = find_related(file_path=file_path, line=line, repo=repo, top_k=top_k, content_types=[content])
        return _render_hits(hits)

    if host == "stdio":
        asyncio.run(server.run_stdio_async())
    else:
        raise ValueError("Unsupported MCP transport. This build supports stdio only.")
