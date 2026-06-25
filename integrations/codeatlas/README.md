# CodeAtlas

CodeAtlas is a token-frugal local code-map utility for agents.
It is designed around two principles:

- Default to compact structure, not full-file dumps.
- Retrieve only the smallest useful snippets needed for the current task.

## Why CodeAtlas

- Repository context is first converted into a compact map (symbols, imports, calls).
- Query operations return small, targeted snippets.
- Sub-agents and MCP clients can use the same command surface.
- Good fit for Claude, Codex, and similar agent workflows.

## Quickstart

Install from source with your preferred flow.

### 1) Install

```bash
pip install .
```

```bash
uv tool install .
```
```bash
# upgrade for tool installs
uv tool upgrade codeatlas
pip install --upgrade .
```

### 2) Run CLI directly

```bash
codeatlas search "authentication flow" . --content all
codeatlas find-related src/model.py 42 . --content code
codeatlas init --agent claude .
codeatlas map .
codeatlas diff --base HEAD~1
```

### 3) Contract + baseline check

`--json` outputs for `map/search/diff` follow the shared contract:

- [docs/contracts/cli_json_schema_v1.md](./docs/contracts/cli_json_schema_v1.md)

Smoke and release checks:

- `make smoke`
- `make rust-smoke`（`codeatlas-rs` 入口快速冒烟）
- `make dual-smoke`（Python + Rust 并行）
- `make validate-contract`
- `make perf`
- `make benchmark`（完整评测链路：map/search + baseline 对比 + JSON/Markdown/CSV 报告）
- `make benchmark-gate`（权威发布闸门：加上状态/迭代/对账样本最小阈值）
- `make release-rust`（发布前可选）

### 4) Run with uvx (no install)

```bash
uvx --from "codeatlas[mcp]" codeatlas --help
```

### Map + Diff v1 workflow

```bash
codeatlas map .                     # build .codeatlas/cache/map.json
codeatlas map . --rebuild            # force full refresh
codeatlas search "save model to disk" . --top-k 8 --content code
codeatlas diff --base HEAD~1         # add/modify/delete/copy/rename summary + map hints
codeatlas diff --cached --top-k 5     # staged summary
codeatlas search "..." --json > hits.json
codeatlas map . --json                # machine-readable map summary (contract v1)
```

## MCP Server

### Claude Code

```bash
claude mcp add codeatlas -s user -- uvx --from "codeatlas[mcp]" codeatlas mcp
```

### Codex

```bash
codex mcp add codeatlas -- uvx --from "codeatlas[mcp]" codeatlas mcp
```

For other harnesses, point MCP command to:
`uvx --from "codeatlas[mcp]" codeatlas mcp`

MCP tools exposed:

- `search(query, repo=".", top_k=6, content="code")`
- `find_related(file_path, line, repo=".", top_k=6, content="code")`

The `content` argument supports `code`, `docs`, `config`, or `all`.

MCP currently exposes `search` and `find_related` first; `map` / `diff` hooks are reserved for the next minor release.

## AGENTS / CLAUDE integration

Add this pattern to `AGENTS.md` / `CLAUDE.md`:

```bash
codeatlas search "save model to disk" . --top-k 10
codeatlas find-related src/train.py 128 .
codeatlas map . # 建议在初始化时先跑一次，后续迭代更快
```

If `codeatlas` is not on PATH, replace with:

```bash
uvx --from "codeatlas[mcp]" codeatlas search "..." .
```

## Sub-agent init

```bash
codeatlas init --agent claude
codeatlas init --agent cursor
codeatlas init --agent gemini
codeatlas init --agent opencode
codeatlas init --agent copilot
codeatlas init --agent kiro
```

By default this creates:

- `.claude/agents/codeatlas-search.md` for Claude Code

and equivalent agent paths for other harnesses.

## Upgrade and cache cleanup

```bash
uv tool upgrade codeatlas
pip install --upgrade .
uv cache clean codeatlas
```

## Onboarding checklist

```bash
make setup && make smoke
```

```bash
just setup && just smoke
```

For roadmap-driven execution:

- [ROADMAP](./docs/ROADMAP.md)
- [Q3 Foundation tasks](./docs/roadmap/Q3-2026-Foundation.md)
- [Operations subtask template](./docs/roadmap/subtasks/ops-bootstrapping.md)

## Content modes

- `code` (default): code-like files only.
- `docs`: markdown/reStructuredText/plain text.
- `config`: JSON/YAML/TOML/INI configuration files.
- `all`: code + docs + config.

## Token model

CodeAtlas output is map-first by design:

- `codeatlas search` returns compact location hints and snippets.
- Full file reads should be a second step, only when a snippet is insufficient.
