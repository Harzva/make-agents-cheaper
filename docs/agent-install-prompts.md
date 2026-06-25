# AgentCheaper Install Prompts

Use these prompts with Codex, Claude Code, Cursor, or another coding agent.

## Safe Install And Audit

```text
Install AgentCheaper from https://github.com/Harzva/make-agents-cheaper.

Prefer this order:
1. If npm is available, run: npm i -g github:Harzva/make-agents-cheaper
2. Verify: agentcheaper --help
3. If npm install fails but Rust/Cargo is available, run: cargo install --git https://github.com/Harzva/make-agents-cheaper
4. Run a safe audit only. Do not edit private config unless I explicitly ask.
5. Report:
   - install method used
   - agentcheaper version/help output
   - whether my Codex or Claude Code setup looks prompt-cache friendly
   - any recommended config changes as a dry-run

Never print API keys, .env values, access files, cookies, raw chat logs, or private provider traces.
```

## One-Shot npx Check

```text
Run AgentCheaper once from GitHub without making persistent config changes:

npx github:Harzva/make-agents-cheaper --help
npx github:Harzva/make-agents-cheaper audit --config ~/.codex/config.toml

Summarize the result and recommend only dry-run changes. Do not print secrets or raw config values.
```

## Product Evaluation Prompt

```text
Use AgentCheaper to evaluate whether this repository can reduce paid uncached input for coding-agent workflows.

Steps:
1. Install AgentCheaper from https://github.com/Harzva/make-agents-cheaper.
2. Run agentcheaper --help.
3. Inspect available examples and eval-center docs.
4. If safe sample JSONL files exist, run agentcheaper eval and agentcheaper task-report.
5. If CodeAtlas is needed, install the local integration with: python3 -m pip install -e integrations/codeatlas
6. Do not run live provider calls unless I explicitly approve.
7. Return a short report with cost, latency, quality gates, and claim boundaries.

Do not expose tokens, access files, cookies, .env values, private traces, raw chat logs, or machine-specific private paths.
```

## Maintainer Release Prompt

```text
Prepare AgentCheaper for a public GitHub release.

Checklist:
1. Run cargo test.
2. Run python3 benchmarks/eval-center/scorers/selftest.py.
3. Run npm run scorecard.
4. Scan tracked files for API keys, .env values, access-file contents, cookies, raw provider traces, raw chat logs, and machine-specific absolute paths.
5. Confirm README install commands:
   - npm i -g github:Harzva/make-agents-cheaper
   - npx github:Harzva/make-agents-cheaper --help
   - cargo install --git https://github.com/Harzva/make-agents-cheaper
6. Report blockers before pushing.

Do not delete unrelated files. Do not publish private raw traces or credentials.
```
