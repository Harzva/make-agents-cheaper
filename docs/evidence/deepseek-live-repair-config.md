# DeepSeek Live Repair Config

Generated: 2026-06-25

This eval slice follows the local `Harzva/deepseek-cli` protocol boundary:

- DeepSeek is the cost-sensitive provider route.
- Provider API CLIs own JSON envelopes, dry-run payload inspection, redacted curl output, and provider contracts.
- The CLI does not execute tool calls; the caller or harness owns tools, permissions, validation, logs, and evidence.

Local reference repository: the Harzva/deepseek-cli checkout recorded in Harzva Hub.

Relevant local files:

- `README.md`: DeepSeek-first API CLI and Agent Skills toolkit with multi-provider fallback.
- `PROVIDERS.md`: maps protocol families to CLIs, including Anthropic Messages and OpenAI-compatible Chat.
- `skills_manifest.json`: includes `deepseek-api`, `anthropic-api`, `kimi-api`, `mimo-api`, and `glm-api`.
- `packages/deepseek-api-cli/skills/deepseek-api/SKILL.md`: says to prefer `--json`, use `--dry-run` before live calls, never print API keys, and leave tool execution to the application or harness.

AgentCheaper live repair uses the harness layer, not the raw DeepSeek CLI, because code repair needs file edits and validation. The configured path is:

```text
DeepSeek Anthropic-compatible API
  -> local proxy with thinking disabled and SSE tool_use translation
  -> Claude Code tool runner
  -> AgentCheaper live repair matrix
  -> sanitized public metrics plus private raw traces
```

The local proxy lives at:

```text
benchmarks/eval-center/scorers/deepseek_anthropic_proxy.py
```

The proxy injects:

```json
{"thinking": {"type": "disabled"}}
```

and translates upstream DeepSeek `tool_use` content blocks into Anthropic stream events:

```text
content_block_start(tool_use)
content_block_delta(input_json_delta)
content_block_stop
```

This is required because Claude Code consumes Anthropic-style streaming tool calls.

The first evidence-bearing run after this configuration is:

```text
benchmarks/eval-center/runs/20260625T030000Z-live-repair-deepseek-tooluse-v1
```

Summary:

- Model route: `deepseek-chat` through Claude Code.
- Matrix: 2 tasks x 2 arms x 1 model x 1 repeat.
- Passed: 4/4.
- Provider-billed cost observed: 4/4.
- Unrelated-change guard passed: 4/4.
- Total provider-billed cost: 0.432087 USD.
- Code-repair score: 88.0, `supported_narrowly`.

Safety note: access files, API keys, private raw traces, and machine-specific paths are used only as local lookup inputs. Do not copy their contents or absolute locations into public artifacts.
