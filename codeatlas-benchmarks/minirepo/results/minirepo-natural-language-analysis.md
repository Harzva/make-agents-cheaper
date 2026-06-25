# CodeAtlas Natural-Language Minirepo Analysis

Benchmark: `codeatlas-minirepo-natural-language-v1`

## Setup

- Fixture repositories: 2 (`toy-agent`, `workflow-kit`)
- Tasks: 10
- Baselines: `codeatlas`, `codeatlas_compact`, `rg_terms`, `rg_read`
- Top-k: 3
- Task mix: natural-language implementation-discovery tasks that avoid exact
  function and file names
- Runner: `CodeAtlas/scripts/ablation_benchmark.py`
- Query plan:
  `codeatlas-benchmarks/minirepo/query-plan-natural-language.json`

## Aggregate Result

| Metric | CodeAtlas | CodeAtlas compact | rg_terms | rg_read |
| --- | ---: | ---: | ---: | ---: |
| OK tasks | 10 / 10 | 10 / 10 | 10 / 10 | 10 / 10 |
| Mean precision@k | 0.3500 | 0.3500 | 0.5333 | 0.0000 |
| Mean recall@k | 0.7000 | 0.7000 | 0.9500 | 0.0000 |
| Mean elapsed ms | 144.80 | 138.80 | 123.00 | 13.50 |
| Mean estimated tokens | 708.60 | 200.90 | 110.80 | 0.00 |

## Interpretation

The second safe fixture strengthens the negative/boundary conclusion for
natural-language discovery. CodeAtlas finds many behavior-described files that
fixed-string `rg_read` misses, but the stronger `rg_terms` baseline remains
better on precision, recall, latency, and returned-token proxy.

`codeatlas_compact` still provides useful serialization evidence: it reduces
mean returned-token proxy from 708.60 to 200.90 without changing retrieval
quality. That is an implementation improvement, not a retrieval win, because
`rg_terms` still returns fewer tokens at 110.80 and higher recall at 0.9500.

## Per-Repo Notes

- `toy-agent`: CodeAtlas recall remains 0.8333, but `rg_terms` recovers all
  expected paths and is cheaper.
- `workflow-kit`: CodeAtlas often finds the implementation file but misses the
  related test or config companion, especially for cache policy, document
  patching, and failure-category serialization tasks.

## Next Improvements

- Add implementation-plus-test companion boosting for ordinary search tasks,
  not only `find-related`.
- Add config-aware query expansion for policy and cache tasks.
- Keep compact output as the default CodeAtlas reporting mode once downstream
  consumers no longer need full JSON chunks.
