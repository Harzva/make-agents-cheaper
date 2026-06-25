---
name: "agentcheaper"
description: "Use when a user wants coding agents to cost less by improving prompt-cache friendliness, stable prefixes, compact context, CodeAtlas retrieval, and evidence-backed cost measurement."
metadata:
  short-description: "Reduce paid uncached input for coding-agent workflows"
---

# AgentCheaper

Use this skill to install and run AgentCheaper, then safely audit coding-agent cost configuration.

## Safety Rules

- Default to report-only.
- Do not modify private config unless the user explicitly asks.
- Never print API keys, `.env` values, access files, cookies, or raw traces.
- Do not promise universal savings.
- Say "reduces paid uncached input" instead of "uses less context" unless total input was measured.

## Install

Prefer npm from GitHub:

```bash
npm i -g github:Harzva/make-agents-cheaper
agentcheaper --help
```

One-shot:

```bash
npx github:Harzva/make-agents-cheaper --help
```

Fallback with Cargo:

```bash
cargo install --git https://github.com/Harzva/make-agents-cheaper
agentcheaper --help
```

## Default Workflow

1. Install AgentCheaper.
2. Run a safe help check:

```bash
agentcheaper --help
```

3. Audit Codex config if present:

```bash
agentcheaper audit --config ~/.codex/config.toml
```

4. Summarize:
   - install method
   - provider and model stability
   - Responses/WebSocket readiness
   - prompt-cache friendliness warnings
   - recommended dry-run changes

5. For evidence work:

```bash
agentcheaper eval --baseline examples/baseline.jsonl --candidate examples/cache-friendly.jsonl
agentcheaper task-report --baseline examples/baseline.jsonl --candidate examples/cache-friendly.jsonl
python3 benchmarks/eval-center/scorers/selftest.py
npm run scorecard
```

## User Explanation

AgentCheaper makes coding agents cheaper when repeated prompt prefixes stay stable enough for official provider prompt caches to hit. It does not hide important context, replay old answers, or change task semantics.
