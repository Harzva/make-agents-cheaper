#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK="${1:-base}"

cd "$ROOT"

case "$TASK" in
  base)
    cargo test --locked
    ;;
  docs-token-accounting)
    grep -qi "token accounting" README.md
    grep -qi "uncached input" README.md
    grep -qi "validation" README.md
    cargo test --locked
    ;;
  cli-jsonl-report)
    cargo test --locked
    cargo run --quiet -- report-jsonl examples/runs.jsonl > task-output.txt
    grep -q "task_id" task-output.txt
    grep -q "cached_input_tokens" task-output.txt
    grep -q "uncached_input_tokens" task-output.txt
    ;;
  parser-comment-whitespace)
    cargo test --locked
    printf '  # comment lines should be ignored\n\nalpha,100,75,10,true\n' > task-output.csv
    cargo run --quiet -- summarize task-output.csv | grep -q 'records=1'
    ;;
  schema-cache-creation)
    cargo test --locked
    cargo run --quiet -- report-jsonl examples/runs.jsonl > task-output.txt
    grep -q "cache_creation_input_tokens" task-output.txt
    grep -qi "cache_creation_input_tokens" README.md
    ;;
  config-warning-rule)
    cargo test --locked
    printf '{"baseline_model":"mimo-v2.5-pro","candidate_model":"mimo-v2.5"}\n' > task-output.json
    cargo run --quiet -- audit-config-pair task-output.json | grep -qi "model drift"
    ;;
  experiment-log-summary)
    cargo test --locked
    cargo run --quiet -- experiment-summary examples/runs.jsonl > task-output.txt
    grep -q "mean_cache_hit_rate" task-output.txt
    grep -q "total_uncached_input_tokens" task-output.txt
    ;;
  failing-test-repair)
    cargo test --locked
    printf 'bad,100,150,10,false\n' > task-output.csv
    cargo run --quiet -- summarize task-output.csv > task-output.txt
    grep -q "uncached_input_tokens=0" task-output.txt
    grep -q "malformed_rows=1" task-output.txt
    ;;
  multi-turn-eval-polish)
    cargo test --locked
    cargo run --quiet -- experiment-summary examples/runs.jsonl > task-output.txt
    grep -q "mean_cache_hit_rate" task-output.txt
    grep -qi "experiment-summary" README.md
    grep -qi "examples/runs.jsonl" README.md
    ;;
  *)
    echo "unknown task: $TASK" >&2
    exit 2
    ;;
esac
