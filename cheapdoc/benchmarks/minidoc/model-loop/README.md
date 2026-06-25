# Cheapdoc Model Edit Loop

This folder holds the provider-agnostic prompt pack and evaluator for the
`cheapdoc` model-edit evidence line.

The current checked-in result is an oracle sanity run. It verifies that the
harness can extract a JSON patch, apply it to the document AST, and score edit
success. It is not a model-in-the-loop result and should not be cited as model
quality evidence.

## Build Prompt Pack

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/build_model_edit_prompt_pack.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --output cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl
```

The prompt pack includes four representations (2 fixtures x 4 = 8 prompts):

Patch representations (model returns a structured patch):

- `candidate_patch`: compact target block view plus id-based JSON patch output.
- `full_json_ast_patch`: full JSON AST plus the same id-based JSON patch output.

Rewrite baselines (model returns the full rewritten document):

- `raw_html_rewrite`: full raw HTML, model returns complete rewritten HTML.
- `markdown_rewrite`: full Markdown, model returns complete rewritten Markdown.

Patch variants ask for one JSON array patch:

```json
[{"op":"replace_text","id":"BLOCK_ID","text":"NEW_TEXT"}]
```

Rewrite variants ask for the complete document with the replacement applied.
The evaluator checks whether the replacement text appears in the rewritten
document's parsed blocks.

## Response JSONL Schema

Provider exports should write one JSON object per prompt:

```json
{
  "prompt_id": "agent-cost-note__edit-b3__candidate_patch",
  "model": "provider/model-name",
  "run_id": "dated-run-id",
  "response_text": "[{\"op\":\"replace_text\",\"id\":\"b3\",\"text\":\"...\"}]",
  "prompt_tokens": 159,
  "completion_tokens": 45,
  "total_tokens": 204,
  "latency_ms": 812.4
}
```

Only `prompt_id`, `model`, and one of `response_text`, `output_text`,
`content`, or `text` are required. Token and latency fields are preserved when
the provider exposes them.

## Run Provider Export

The runner writes raw provider exports under `private/cheapdoc-model-loop/` by
default. That directory is ignored by the root `.gitignore`.

Echo sanity path:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/run_model_provider_export.py \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --mode echo_sanity \
  --run-id echo-sanity-2026-05-31 \
  --output-dir private/cheapdoc-model-loop
```

Provider wrapper path:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/run_model_provider_export.py \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --mode command \
  --command path/to/provider-wrapper \
  --run-id 2026-05-31-provider-run \
  --model provider/model-name \
  --output-dir private/cheapdoc-model-loop
```

For `--mode command`, the wrapper receives one prompt JSON object on stdin and
should print either a JSON object or response text on stdout. The runner stores
the raw output privately, then the normalization command below produces the
public-safe evaluator input.

The public template wrapper shows this contract without credentials:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/run_model_provider_export.py \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --mode command \
  --command "python3 cheapdoc/benchmarks/minidoc/model-loop/examples/provider_wrapper_template.py --offline-echo" \
  --run-id template-wrapper-sanity-2026-05-31 \
  --model template-wrapper-not-a-model \
  --output-dir private/cheapdoc-model-loop
```

The template lives at
`cheapdoc/benchmarks/minidoc/model-loop/examples/provider_wrapper_template.py`.
Its `--offline-echo` mode is contract sanity only.

## Normalize Provider Exports

Raw provider exports should stay outside the public repository unless they have
been separately reviewed. The adapter below converts common response shapes into
the safe evaluator JSONL schema and drops unrelated raw fields:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/normalize_model_provider_exports.py \
  --input path/to/private-provider-export.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/provider-responses.normalized.jsonl \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --run-id 2026-05-31-provider-run
```

Normalize the echo sanity raw export:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/normalize_model_provider_exports.py \
  --input private/cheapdoc-model-loop/echo-sanity-2026-05-31/raw-provider-export.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/runner-echo-sanity-normalized.jsonl \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --run-id echo-sanity-2026-05-31
```

The checked-in sanitized adapter sample is only a format test:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/normalize_model_provider_exports.py \
  --input cheapdoc/benchmarks/minidoc/model-loop/samples/provider-export-sanitized-sample.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-normalized.jsonl \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --run-id sanitized-adapter-sample
```

It writes:

- `cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-normalized.jsonl`
- `cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-normalized.summary.json`
- `cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-normalized.summary.md`

## Evaluate Responses

Oracle sanity verifier:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/evaluate_model_edit_runs.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --responses cheapdoc/benchmarks/minidoc/model-loop/samples/oracle-sanity-responses.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/oracle-sanity-eval.json \
  --run-type oracle_sanity
```

External model run:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/evaluate_model_edit_runs.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --responses path/to/provider-responses.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/provider-edit-eval.json \
  --run-type external_model
```

Sanitized adapter sample evaluation:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/evaluate_model_edit_runs.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --responses cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-normalized.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-eval.json \
  --run-type oracle_sanity
```

Runner echo sanity evaluation:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/evaluate_model_edit_runs.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --responses cheapdoc/benchmarks/minidoc/model-loop/results/runner-echo-sanity-normalized.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/runner-echo-sanity-eval.json \
  --run-type external_model
```

Template wrapper sanity normalization and evaluation:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/normalize_model_provider_exports.py \
  --input private/cheapdoc-model-loop/template-wrapper-sanity-2026-05-31/raw-provider-export.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/template-wrapper-sanity-normalized.jsonl \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --run-id template-wrapper-sanity-2026-05-31

python3 cheapdoc/benchmarks/minidoc/scripts/evaluate_model_edit_runs.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --responses cheapdoc/benchmarks/minidoc/model-loop/results/template-wrapper-sanity-normalized.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/template-wrapper-sanity-eval.json \
  --run-type external_model
```

## Quickstart: Live Anthropic Run

Prerequisites: `pip install anthropic` and an `ANTHROPIC_API_KEY` environment variable set in your shell.

```bash
# 1. Build prompt pack (8 prompts: 2 fixtures x 4 representations)
python3 cheapdoc/benchmarks/minidoc/scripts/build_model_edit_prompt_pack.py

# 2. Run all 8 prompts through Claude
RUN_ID="anthropic-$(date +%Y%m%d)"
python3 cheapdoc/benchmarks/minidoc/scripts/run_model_provider_export.py \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --mode command \
  --command "python3 cheapdoc/benchmarks/minidoc/model-loop/examples/provider_wrapper_anthropic.py" \
  --run-id "$RUN_ID" \
  --model anthropic/claude-sonnet-4-20250514 \
  --output-dir private/cheapdoc-model-loop

# 3. Normalize
python3 cheapdoc/benchmarks/minidoc/scripts/normalize_model_provider_exports.py \
  --input "private/cheapdoc-model-loop/$RUN_ID/raw-provider-export.jsonl" \
  --output "cheapdoc/benchmarks/minidoc/model-loop/results/anthropic-$RUN_ID-normalized.jsonl" \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --run-id "$RUN_ID"

# 4. Evaluate
python3 cheapdoc/benchmarks/minidoc/scripts/evaluate_model_edit_runs.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --responses "cheapdoc/benchmarks/minidoc/model-loop/results/anthropic-$RUN_ID-normalized.jsonl" \
  --output "cheapdoc/benchmarks/minidoc/model-loop/results/anthropic-$RUN_ID-eval.json" \
  --run-type external_model
```

The evaluation output compares all four representations side-by-side:
success rate, input/output tokens, latency, and response token proxy.

## Current Boundary

The checked-in `oracle-sanity-eval.*` files prove evaluator behavior only.
The checked-in sanitized provider-export sample proves adapter behavior only.
The checked-in `runner-echo-sanity-*` files prove the private raw-export runner
path only.
The checked-in `template-wrapper-sanity-*` files prove the provider-wrapper
stdin/stdout contract only.
Before the paper claims model edit quality, this directory needs a dated
provider response JSONL and a generated `external_model` evaluation result.
