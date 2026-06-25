# Cheapdoc Minidoc Benchmark

This benchmark is the first runnable slice for the cheapdoc evidence line in the
root AgentCheaper roadmap.

It compares four model-facing representations for small document tasks:

- raw HTML;
- full Markdown;
- full JSON AST;
- harness compact block view plus an id-based patch.

The core runner is stdlib-only and does not call a model. If `tiktoken` is
installed, it also records provider-like token counts with the `o200k_base`
encoding by default. The benchmark measures deterministic representation size,
local parse/render/patch time, patch validity, and render fidelity so later
model-in-the-loop experiments can reuse the same fixture and metric shape.

## Run

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/run_minidoc_benchmark.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --output cheapdoc/benchmarks/minidoc/results/minidoc-summary.json
```

Disable provider-tokenizer counts if you need a pure-stdlib run:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/run_minidoc_benchmark.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --output cheapdoc/benchmarks/minidoc/results/minidoc-summary.json \
  --provider-tokenizer none
```

## Outputs

- `results/minidoc-summary.json`: machine-readable safe result summary.
- `results/minidoc-summary.md`: table for roadmap/paper notes.
- `model-loop/prompts/minidoc-model-edit-prompts.jsonl`: provider-agnostic
  model-edit prompt pack.
- `model-loop/results/oracle-sanity-eval.json`: evaluator sanity output, not a
  model quality result.
- `model-loop/results/provider-export-sanitized-normalized.jsonl`: sanitized
  adapter format test output, not a model quality result.
- `model-loop/results/runner-echo-sanity-normalized.jsonl`: private raw-export
  runner sanity output, not a model quality result.
- `model-loop/examples/provider_wrapper_template.py`: command-mode provider
  wrapper contract template, not a provider implementation.

## Model Edit Protocol

Build the model-edit prompt pack:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/build_model_edit_prompt_pack.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --output cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl
```

Validate the evaluator with the oracle sanity responses:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/evaluate_model_edit_runs.py \
  --manifest cheapdoc/benchmarks/minidoc/manifest.json \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --responses cheapdoc/benchmarks/minidoc/model-loop/samples/oracle-sanity-responses.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/oracle-sanity-eval.json \
  --run-type oracle_sanity
```

Normalize the sanitized provider-export sample:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/normalize_model_provider_exports.py \
  --input cheapdoc/benchmarks/minidoc/model-loop/samples/provider-export-sanitized-sample.jsonl \
  --output cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-normalized.jsonl \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --run-id sanitized-adapter-sample
```

Exercise the private raw-export runner path:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/run_model_provider_export.py \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --mode echo_sanity \
  --run-id echo-sanity-2026-05-31 \
  --output-dir private/cheapdoc-model-loop
```

Exercise the command-mode wrapper contract:

```bash
python3 cheapdoc/benchmarks/minidoc/scripts/run_model_provider_export.py \
  --prompt-pack cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl \
  --mode command \
  --command "python3 cheapdoc/benchmarks/minidoc/model-loop/examples/provider_wrapper_template.py --offline-echo" \
  --run-id template-wrapper-sanity-2026-05-31 \
  --model template-wrapper-not-a-model \
  --output-dir private/cheapdoc-model-loop
```

## Current Limit

The benchmark now records both `regex_proxy_v0` and optional
`tiktoken:o200k_base` counts when `tiktoken` is available. It is still a
deterministic representation benchmark. The model-loop evaluator is wired, but
the checked-in oracle sanity, sanitized adapter, runner echo, and wrapper
template outputs are not model-in-the-loop edit benchmarks.
