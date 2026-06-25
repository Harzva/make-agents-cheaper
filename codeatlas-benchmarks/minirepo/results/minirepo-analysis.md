# CodeAtlas Minirepo Analysis

Benchmark: `codeatlas-minirepo-smoke-v0`

## Setup

- Fixture repositories: 1 (`toy-agent`)
- Tasks: 6
- Baselines: `codeatlas`, `codeatlas_compact`, `rg_read`
- Top-k: 3
- Task mix: 4 codemap, 2 coderesearch
- Runner: `CodeAtlas/scripts/ablation_benchmark.py`

## Aggregate Result

| Metric | CodeAtlas | CodeAtlas compact | rg_read |
| --- | ---: | ---: | ---: |
| OK tasks | 6 / 6 | 6 / 6 | 6 / 6 |
| Mean precision@k | 0.4167 | 0.4167 | 0.5556 |
| Mean recall@k | 0.5833 | 0.5833 | 0.8333 |
| Mean elapsed ms | 137.33 | 138.83 | 14.00 |
| Mean estimated tokens | 314.17 | 112.00 | 113.50 |

## Interpretation

This smoke benchmark remains a mixed/negative result for the current CodeAtlas
retrieval implementation on tiny exact-symbol tasks. `rg_read` is much faster
and has better precision/recall because the queries are literal identifiers and
the fixture repository is very small.

The new `codeatlas_compact` ablation is useful: it keeps the same retrieved
paths and therefore the same precision/recall as full CodeAtlas, while reducing
mean estimated tokens from 314.17 to 112.00. This confirms that a large part of
the earlier token overhead was serialization/output shape, not retrieval
content alone. It does not repair ranking, recall, or latency.

## Failure Analysis

- `q03-render-report`: CodeAtlas returned `src/toy_agent/__init__.py` but missed
  `src/toy_agent/reporting.py`. The import/export alias was ranked above the
  implementation file, showing an implementation-vs-reexport ranking issue.
- `q06-missing-symbol-negative`: both systems returned no relevant result, which
  is the expected negative case.
- Exact-symbol queries favor `rg_read`; later benchmarks need natural-language
  and multi-hop tasks where deterministic maps should provide more value.
- Compact CodeAtlas output removes most JSON serialization overhead, but the
  current map/search ranking still needs implementation-definition boosting.

## Next Improvements

- Add implementation-definition boosting over import/export aliases.
- Add `find-related` tasks where map structure can matter more than exact grep.
- Add larger fixtures so indexing overhead and cached search behavior are
  measured in a realistic regime.
- Keep `codeatlas_compact` in future runs as the required output-shape ablation.
