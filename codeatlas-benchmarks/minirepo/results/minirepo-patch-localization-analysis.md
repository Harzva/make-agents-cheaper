# CodeAtlas Patch-Localization Minirepo Analysis

Benchmark: `codeatlas-minirepo-patch-localization-v0`

## Setup

- Fixture repositories: 2 (`toy-agent`, `workflow-kit`)
- Tasks: 5
- Baselines: `codeatlas`, `codeatlas_compact`, `rg_terms`, `full_context`
- Top-k: 5 for retrieval baselines; `full_context` is evaluated over every
  returned file because it represents broad repository context
- Task mix: bug/change descriptions with expected edit-context files
- Runner: `CodeAtlas/scripts/ablation_benchmark.py`
- Query plan:
  `codeatlas-benchmarks/minirepo/query-plan-patch-localization.json`

## Aggregate Result

| Metric | CodeAtlas | CodeAtlas compact | rg_terms | full_context |
| --- | ---: | ---: | ---: | ---: |
| OK tasks | 5 / 5 | 5 / 5 | 5 / 5 | 5 / 5 |
| Mean precision@k | 0.3900 | 0.3900 | 0.5600 | 0.1966 |
| Mean recall@k | 0.8000 | 0.8000 | 1.0000 | 1.0000 |
| Mean elapsed ms | 143.40 | 140.80 | 161.40 | 2.00 |
| Mean estimated tokens | 1184.20 | 320.40 | 157.20 | 1207.80 |

## Interpretation

This first patch-localization slice gives CodeAtlas a deterministic downstream
task-success proxy, but it is negative/boundary evidence for the current search
ranking. CodeAtlas localizes all toy-agent edit files and the workflow-kit
planner bug, but misses test companions for workflow-kit metric and document
patch tasks. `rg_terms` reaches full recall with fewer returned-token proxy
than compact CodeAtlas.

`full_context` is useful as an upper-bound control: it gets full recall by
reading every eligible file, but its precision and token cost are poor. This
keeps the paper story honest: lower context is only useful if edit-file recall
is preserved.

## Per-Task Notes

- `patch01-unknown-block-validation`: CodeAtlas and `rg_terms` both recover
  the patch implementation and test.
- `patch02-cache-mode-routing`: CodeAtlas and `rg_terms` both recover router
  code and config.
- `patch03-local-validation-lane`: CodeAtlas, `rg_terms`, and `full_context`
  all recover planner, policy, and planner tests.
- `patch04-jsonl-failure-category`: CodeAtlas finds implementation but misses
  the metric test.
- `patch05-document-block-guard`: CodeAtlas finds implementation but misses
  the document test.

## Next Improvements

- Reuse test-companion relation hints inside ordinary search for patch tasks.
- Add an explicit localization output mode that returns edit-context paths
  without full snippets.
- Add a model-in-the-loop repair task only after deterministic edit-file recall
  is competitive with lexical baselines.
