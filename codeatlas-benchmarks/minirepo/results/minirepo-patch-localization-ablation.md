# CodeAtlas Ablation Benchmark

Generated at: 2026-05-31T04:14:18.611344+00:00

- total tasks: 5
- completed: 5

## Baseline Coverage

- codeatlas: error:0, ok:5, unavailable:0
- codeatlas_compact: error:0, ok:5, unavailable:0
- codeatlas_related: error:0, ok:0, unavailable:0
- codeatlas_related_compact: error:0, ok:0, unavailable:0
- rg_read: error:0, ok:0, unavailable:0
- rg_terms: error:0, ok:5, unavailable:0
- full_context: error:0, ok:5, unavailable:0
- mcp_code_graph: error:0, ok:0, unavailable:0
- codegraphcontext: error:0, ok:0, unavailable:0

## Results
- toy-agent | patch_localization | patch01-unknown-block-validation | bug: replace text patches with an unknown block id must be rejected before applying the edit
  - codeatlas: ok, elapsed=145ms, precision@k=0.5, recall@k=1.0
  - codeatlas_compact: ok, elapsed=141ms, precision@k=0.5, recall@k=1.0
  - rg_terms: ok, elapsed=154ms, precision@k=1.0, recall@k=1.0
  - full_context: ok, elapsed=2ms, precision@k=0.2222222222222222, recall@k=1.0
- toy-agent | patch_localization | patch02-cache-mode-routing | bug: search render and patch tasks should stay in the harness only when stable prefix cache mode is configured
  - codeatlas: ok, elapsed=142ms, precision@k=0.4, recall@k=1.0
  - codeatlas_compact: ok, elapsed=141ms, precision@k=0.4, recall@k=1.0
  - rg_terms: ok, elapsed=182ms, precision@k=0.4, recall@k=1.0
  - full_context: ok, elapsed=1ms, precision@k=0.2222222222222222, recall@k=1.0
- workflow-kit | patch_localization | patch03-local-validation-lane | bug: validation work is routed to the model even though local validation is enabled and deterministic budget is available
  - codeatlas: ok, elapsed=136ms, precision@k=0.6, recall@k=1.0
  - codeatlas_compact: ok, elapsed=140ms, precision@k=0.6, recall@k=1.0
  - rg_terms: ok, elapsed=151ms, precision@k=0.6, recall@k=1.0
  - full_context: ok, elapsed=3ms, precision@k=0.23076923076923078, recall@k=1.0
- workflow-kit | patch_localization | patch04-jsonl-failure-category | bug: exported JSONL metric rows drop the failure category for unsuccessful benchmark records
  - codeatlas: ok, elapsed=151ms, precision@k=0.2, recall@k=0.5
  - codeatlas_compact: ok, elapsed=141ms, precision@k=0.2, recall@k=0.5
  - rg_terms: ok, elapsed=155ms, precision@k=0.4, recall@k=1.0
  - full_context: ok, elapsed=2ms, precision@k=0.15384615384615385, recall@k=1.0
- workflow-kit | patch_localization | patch05-document-block-guard | bug: document replacement accepts an unknown block id instead of raising an error and keeping patch validation deterministic
  - codeatlas: ok, elapsed=143ms, precision@k=0.25, recall@k=0.5
  - codeatlas_compact: ok, elapsed=141ms, precision@k=0.25, recall@k=0.5
  - rg_terms: ok, elapsed=165ms, precision@k=0.4, recall@k=1.0
  - full_context: ok, elapsed=2ms, precision@k=0.15384615384615385, recall@k=1.0
