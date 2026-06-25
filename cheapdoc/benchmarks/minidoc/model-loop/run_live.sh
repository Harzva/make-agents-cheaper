#!/usr/bin/env bash
# Quickstart: run the full cheapdoc model-in-loop pipeline with Anthropic.
#
# Prerequisites:
#   pip install anthropic
#   Set ANTHROPIC_API_KEY in your shell before running live provider calls.
#
# Usage:
#   bash cheapdoc/benchmarks/minidoc/model-loop/run_live.sh [model-id]
#
# Default model: claude-sonnet-4-20250514

set -euo pipefail

MODEL="${1:-claude-sonnet-4-20250514}"
RUN_ID="anthropic-$(date +%Y%m%d-%H%M%S)"
PROMPT_PACK="cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl"
MANIFEST="cheapdoc/benchmarks/minidoc/manifest.json"
PRIVATE_DIR="private/cheapdoc-model-loop"
RESULTS_DIR="cheapdoc/benchmarks/minidoc/model-loop/results"
WRAPPER="cheapdoc/benchmarks/minidoc/model-loop/examples/provider_wrapper_anthropic.py"

echo "=== cheapdoc model-in-loop live run ==="
echo "model:  $MODEL"
echo "run_id: $RUN_ID"
echo ""

echo "[1/4] Building prompt pack..."
python3 cheapdoc/benchmarks/minidoc/scripts/build_model_edit_prompt_pack.py \
  --manifest "$MANIFEST" \
  --output "$PROMPT_PACK"

echo ""
echo "[2/4] Running prompts through $MODEL..."
python3 cheapdoc/benchmarks/minidoc/scripts/run_model_provider_export.py \
  --prompt-pack "$PROMPT_PACK" \
  --mode command \
  --command "python3 $WRAPPER --model $MODEL" \
  --run-id "$RUN_ID" \
  --model "anthropic/$MODEL" \
  --output-dir "$PRIVATE_DIR"

echo ""
echo "[3/4] Normalizing..."
python3 cheapdoc/benchmarks/minidoc/scripts/normalize_model_provider_exports.py \
  --input "$PRIVATE_DIR/$RUN_ID/raw-provider-export.jsonl" \
  --output "$RESULTS_DIR/anthropic-$RUN_ID-normalized.jsonl" \
  --prompt-pack "$PROMPT_PACK" \
  --run-id "$RUN_ID"

echo ""
echo "[4/4] Evaluating..."
python3 cheapdoc/benchmarks/minidoc/scripts/evaluate_model_edit_runs.py \
  --manifest "$MANIFEST" \
  --prompt-pack "$PROMPT_PACK" \
  --responses "$RESULTS_DIR/anthropic-$RUN_ID-normalized.jsonl" \
  --output "$RESULTS_DIR/anthropic-$RUN_ID-eval.json" \
  --run-type external_model

echo ""
echo "=== Done ==="
echo "Evaluation:  $RESULTS_DIR/anthropic-$RUN_ID-eval.json"
echo "Markdown:    $RESULTS_DIR/anthropic-$RUN_ID-eval.md"
