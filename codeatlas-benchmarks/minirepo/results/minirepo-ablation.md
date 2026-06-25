# CodeAtlas Ablation Benchmark

Generated at: 2026-05-31T04:02:54.940344+00:00

- total tasks: 6
- completed: 6

## Baseline Coverage

- codeatlas: error:0, ok:6, unavailable:0
- codeatlas_compact: error:0, ok:6, unavailable:0
- codeatlas_related: error:0, ok:0, unavailable:0
- codeatlas_related_compact: error:0, ok:0, unavailable:0
- rg_read: error:0, ok:6, unavailable:0
- rg_terms: error:0, ok:0, unavailable:0
- mcp_code_graph: error:0, ok:0, unavailable:0
- codegraphcontext: error:0, ok:0, unavailable:0

## Results
- toy-agent | codemap | q01-route-task | route_task
  - codeatlas: ok, elapsed=134ms, precision@k=0.5, recall@k=1.0
  - codeatlas_compact: ok, elapsed=133ms, precision@k=0.5, recall@k=1.0
  - rg_read: ok, elapsed=14ms, precision@k=0.3333333333333333, recall@k=1.0
- toy-agent | codemap | q02-validate-patch | validate_patch
  - codeatlas: ok, elapsed=138ms, precision@k=0.5, recall@k=0.5
  - codeatlas_compact: ok, elapsed=142ms, precision@k=0.5, recall@k=0.5
  - rg_read: ok, elapsed=14ms, precision@k=0.6666666666666666, recall@k=1.0
- toy-agent | codemap | q03-render-report | render_report
  - codeatlas: ok, elapsed=139ms, precision@k=0.0, recall@k=0.0
  - codeatlas_compact: ok, elapsed=149ms, precision@k=0.0, recall@k=0.0
  - rg_read: ok, elapsed=14ms, precision@k=0.3333333333333333, recall@k=1.0
- toy-agent | coderesearch | q04-cache-mode-config | cache_mode
  - codeatlas: ok, elapsed=137ms, precision@k=1.0, recall@k=1.0
  - codeatlas_compact: ok, elapsed=127ms, precision@k=1.0, recall@k=1.0
  - rg_read: ok, elapsed=13ms, precision@k=1.0, recall@k=1.0
- toy-agent | coderesearch | q05-deterministic-offloading-docs | deterministic offloading
  - codeatlas: ok, elapsed=127ms, precision@k=0.5, recall@k=1.0
  - codeatlas_compact: ok, elapsed=140ms, precision@k=0.5, recall@k=1.0
  - rg_read: ok, elapsed=15ms, precision@k=1.0, recall@k=1.0
- toy-agent | codemap | q06-missing-symbol-negative | missing_symbol_for_negative_case
  - codeatlas: ok, elapsed=149ms, precision@k=0.0, recall@k=0.0
  - codeatlas_compact: ok, elapsed=142ms, precision@k=0.0, recall@k=0.0
  - rg_read: ok, elapsed=14ms, precision@k=0.0, recall@k=0.0
