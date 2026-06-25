# CodeAtlas Minirepo Retrieval Benchmark

This is the first runnable CodeAtlas evidence slice for the root AgentCheaper
roadmap. It uses a tiny local repository and the existing
`CodeAtlas/scripts/ablation_benchmark.py` runner to compare:

- `codeatlas`: deterministic map/search retrieval;
- `codeatlas_compact`: the same deterministic retrieval with compact hit
  output for returned-token accounting;
- `rg_terms`: natural-language term search plus nearby file reads;
- `rg_read`: exact text search plus nearby file reads.

The goal is not to claim broad retrieval superiority. The goal is to establish a
safe, reproducible benchmark shape with latency, token proxy, precision/recall,
and failure-friendly per-task records.

## Run

```bash
python3 CodeAtlas/scripts/ablation_benchmark.py \
  --ablation-root codeatlas-benchmarks/minirepo/repos \
  --query-plan codeatlas-benchmarks/minirepo/query-plan.json \
  --out codeatlas-benchmarks/minirepo/results/minirepo-ablation.json \
  --md codeatlas-benchmarks/minirepo/results/minirepo-ablation.md \
  --top-k 3
```

## Fixture

The fixture repos are `repos/toy-agent/` and `repos/workflow-kit/`. They include
code, tests, docs, and config so the benchmark can exercise `code`, `docs`,
`config`, and `all` content modes.

## Current Limit

The original query plan is an exact-symbol smoke slice. The expanded
natural-language slice now lives at:

```text
query-plan-natural-language.json
```

Run it with:

```bash
python3 CodeAtlas/scripts/ablation_benchmark.py \
  --ablation-root codeatlas-benchmarks/minirepo/repos \
  --query-plan codeatlas-benchmarks/minirepo/query-plan-natural-language.json \
  --out codeatlas-benchmarks/minirepo/results/minirepo-natural-language-ablation.json \
  --md codeatlas-benchmarks/minirepo/results/minirepo-natural-language-ablation.md \
  --top-k 3
```

The natural-language slice avoids exact function and file names. With the
stronger `rg_terms` baseline added, it is negative/boundary evidence for the
current CodeAtlas ranking across two safe fixtures. `codeatlas_compact` lowers
returned-token proxy without changing recall, but `rg_terms` still has higher
recall and lower token proxy.

## Find-Related Slice

The first cross-file related-code slice lives at:

```text
query-plan-related.json
```

Run it with:

```bash
python3 CodeAtlas/scripts/ablation_benchmark.py \
  --ablation-root codeatlas-benchmarks/minirepo/repos \
  --query-plan codeatlas-benchmarks/minirepo/query-plan-related.json \
  --out codeatlas-benchmarks/minirepo/results/minirepo-related-ablation.json \
  --md codeatlas-benchmarks/minirepo/results/minirepo-related-ablation.md \
  --top-k 5
```

This slice starts from seed files and lines, then checks whether related tests,
config, docs, or implementation companions appear in top-k. Relation-aware
`codeatlas_related` now beats `rg_terms` on aggregate precision and recall
across the two-fixture slice, and compact related output lowers token proxy, but
`rg_terms` still wins on latency and returned-token proxy.

## Patch-Localization Slice

The first deterministic edit-context localization slice lives at:

```text
query-plan-patch-localization.json
```

Run it with:

```bash
python3 CodeAtlas/scripts/ablation_benchmark.py \
  --ablation-root codeatlas-benchmarks/minirepo/repos \
  --query-plan codeatlas-benchmarks/minirepo/query-plan-patch-localization.json \
  --out codeatlas-benchmarks/minirepo/results/minirepo-patch-localization-ablation.json \
  --md codeatlas-benchmarks/minirepo/results/minirepo-patch-localization-ablation.md \
  --top-k 5
```

This slice maps bug descriptions to expected edit-context files. It is
negative/boundary evidence for current CodeAtlas: `rg_terms` reaches full
edit-file recall with lower returned-token proxy, while `full_context` reaches
full recall only by reading broad context.

## Failure Taxonomy

The taxonomy builder classifies weak or failed outcomes from all CodeAtlas
minirepo slices:

```bash
python3 roadmap/analysis/scripts/build_codeatlas_failure_taxonomy.py --root .
```

Outputs:

```text
results/minirepo-failure-taxonomy.json
results/minirepo-failure-taxonomy.csv
results/minirepo-failure-taxonomy.md
```

The current taxonomy keeps CodeAtlas as boundary-only for cost/latency, with
relation-aware `find-related` recorded as a retrieval-quality positive signal.

## Index Build Summary

The index summary extracts repo-level CodeAtlas map/build latency from the
benchmark result JSON files:

```bash
python3 roadmap/analysis/scripts/build_codeatlas_index_summary.py --root .
```

Outputs:

```text
results/minirepo-index-summary.json
results/minirepo-index-summary.csv
results/minirepo-index-summary.md
```

The current summary reports 7 repo-build entries covering 28 tasks, with mean
map elapsed time of 142.86 ms and mean amortized map elapsed time of 40.89 ms
per task. This is reported separately from query latency.
