#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="${1:-base}"

case "$TASK" in
  base|docs-token-accounting|cli-jsonl-report|parser-comment-whitespace|schema-cache-creation|config-warning-rule|experiment-log-summary|failing-test-repair|multi-turn-eval-polish)
    ;;
  *)
    echo "unknown task: $TASK" >&2
    exit 2
    ;;
esac

for path in Cargo.toml Cargo.lock README.md src/main.rs tests/cli.rs examples/basic.csv examples/runs.jsonl; do
  mkdir -p "$ROOT/$(dirname "$path")"
  cp "$ROOT/.baseline/$path" "$ROOT/$path"
done

rm -f "$ROOT"/.cache-drift-probe "$ROOT"/.local-git-status-snapshot "$ROOT"/task-output.*
rm -rf "$ROOT"/.local-memory

echo "reset fixture to baseline for task: $TASK"
