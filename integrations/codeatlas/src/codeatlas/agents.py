"""Templates and helpers for generated sub-agent prompts."""

from __future__ import annotations

from pathlib import Path


SUB_AGENT_TEMPLATES = {
    "claude": (
        "# CodeAtlas Search Sub-Agent\n\n"
        "You are CodeAtlas Search, a utility agent for token-frugal repository lookup.\n"
        "Use `codeatlas search` for natural-language or symbol-oriented lookup instead of full-file reads.\n\n"
        "Examples:\n"
        "- `codeatlas search \"authentication flow\" . --content all`\n"
        "- `codeatlas search \"database host port\" . --content config`\n"
        "- `codeatlas find-related model.py 42 .`\n\n"
        "Keep results short, check returned chunks first, and inspect full files only when needed.\n"
    ),
    "cursor": (
        "# CodeAtlas Search Sub-Agent\n\n"
        "Use this agent when searching code, docs, or config with natural-language queries.\n"
        "Preferred commands:\n"
        "- `codeatlas search \"...\" . --content all`\n"
        "- `codeatlas find-related <file> <line> .`\n"
    ),
    "gemini": (
        "# CodeAtlas Search Sub-Agent\n\n"
        "Search with code-aware chunks through the CodeAtlas CLI:\n"
        "- `codeatlas search \"...\" . --content all`\n"
        "- `codeatlas find-related <file> <line> .`\n"
    ),
    "opencode": (
        "# CodeAtlas Search Sub-Agent\n\n"
        "Use `codeatlas search` and `codeatlas find-related` to locate code, docs, and configuration snippets.\n"
    ),
    "copilot": (
        "# CodeAtlas Search Sub-Agent\n\n"
        "Use `codeatlas search` for targeted local codebase retrieval.\n"
    ),
    "kiro": (
        "# CodeAtlas Search Sub-Agent\n\n"
        "Use `codeatlas search` or `codeatlas find-related` to quickly inspect relevant chunks.\n"
    ),
}


AGENT_PATHS = {
    "claude": ".claude/agents/codeatlas-search.md",
    "cursor": ".cursor/agents/codeatlas-search.md",
    "gemini": ".gemini/agents/codeatlas-search.md",
    "opencode": ".opencode/agents/codeatlas-search.md",
    "copilot": ".github/agents/codeatlas-search.md",
    "kiro": ".kiro/agents/codeatlas-search.md",
}


def write_agent(project_root: Path, agent: str) -> Path:
    agent_key = agent.lower().strip()
    if agent_key not in AGENT_PATHS:
        raise ValueError(f"unsupported agent: {agent}")

    target_path = project_root / AGENT_PATHS[agent_key]
    target_path.parent.mkdir(parents=True, exist_ok=True)
    content = SUB_AGENT_TEMPLATES.get(agent_key, SUB_AGENT_TEMPLATES["claude"])
    target_path.write_text(content, encoding="utf-8")
    return target_path
