# CodeAtlas Find-Related Minirepo Analysis

Benchmark: `codeatlas-minirepo-related-v1`

## Setup

- Fixture repositories: 2 (`toy-agent`, `workflow-kit`)
- Tasks: 7
- Baselines: `codeatlas_related`, `codeatlas_related_compact`, `rg_terms`
- Top-k: 5
- Task mix: seed-file cross-file relation tasks
- Runner: `CodeAtlas/scripts/ablation_benchmark.py`
- Query plan:
  `codeatlas-benchmarks/minirepo/query-plan-related.json`

## Aggregate Result

| Metric | CodeAtlas related | CodeAtlas related compact | rg_terms |
| --- | ---: | ---: | ---: |
| OK tasks | 7 / 7 | 7 / 7 | 7 / 7 |
| Mean precision@k | 0.4000 | 0.4000 | 0.3000 |
| Mean recall@k | 0.9286 | 0.9286 | 0.8095 |
| Mean elapsed ms | 137.14 | 136.71 | 110.00 |
| Mean estimated tokens | 1786.14 | 352.29 | 166.71 |

## Interpretation

The expanded `find-related` slice preserves the best current CodeAtlas signal.
Across two safe fixtures, relation-aware CodeAtlas beats `rg_terms` on mean
precision and recall. The strongest positive cases are package export-to-
implementation tasks, where deterministic import/export hints recover files
that lexical query terms miss.

This is still not a cost or latency win. Compact related output reduces the
token proxy from 1786.14 to 352.29, but `rg_terms` still returns fewer tokens at
166.71 and remains faster. The paper claim should stay narrow: deterministic
relation hints improve structural retrieval quality, while the current output
and Python query path still need cost work.

## Per-Repo Notes

- `toy-agent`: CodeAtlas related recall remains 1.0000 after reranking.
- `workflow-kit`: CodeAtlas related recall is 0.8333. It recovers all re-
  exported implementation files, but misses `config/policy.toml` for the
  planner relation because the current relation heuristic over-weights tests.

## Next Improvements

- Add docs/config-specific relation weights so policy files are not buried by
  generic test hits.
- Add relation-only compact output that returns path, relation label, and one
  short rationale instead of full snippets.
- Keep this slice as the main positive CodeAtlas-quality signal until cost and
  latency improve.
