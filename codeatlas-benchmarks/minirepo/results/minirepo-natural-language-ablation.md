# CodeAtlas Ablation Benchmark

Generated at: 2026-05-31T04:14:20.615013+00:00

- total tasks: 10
- completed: 10

## Baseline Coverage

- codeatlas: error:0, ok:10, unavailable:0
- codeatlas_compact: error:0, ok:10, unavailable:0
- codeatlas_related: error:0, ok:0, unavailable:0
- codeatlas_related_compact: error:0, ok:0, unavailable:0
- rg_read: error:0, ok:10, unavailable:0
- rg_terms: error:0, ok:10, unavailable:0
- full_context: error:0, ok:0, unavailable:0
- mcp_code_graph: error:0, ok:0, unavailable:0
- codegraphcontext: error:0, ok:0, unavailable:0

## Results
- toy-agent | natural_language | nl01-harness-routing-decision | choose whether a task should run in the harness or be sent to the model
  - codeatlas: ok, elapsed=137ms, precision@k=0.3333333333333333, recall@k=1.0
  - codeatlas_compact: ok, elapsed=141ms, precision@k=0.3333333333333333, recall@k=1.0
  - rg_terms: ok, elapsed=88ms, precision@k=0.3333333333333333, recall@k=1.0
  - rg_read: ok, elapsed=14ms, precision@k=0.0, recall@k=0.0
- toy-agent | natural_language | nl02-document-edit-validation | check that a document edit points at an existing block and provides replacement text
  - codeatlas: ok, elapsed=137ms, precision@k=0.5, recall@k=0.5
  - codeatlas_compact: ok, elapsed=139ms, precision@k=0.5, recall@k=0.5
  - rg_terms: ok, elapsed=126ms, precision@k=1.0, recall@k=1.0
  - rg_read: ok, elapsed=15ms, precision@k=0.0, recall@k=0.0
- toy-agent | natural_language | nl03-markdown-metrics-table | produce a markdown benchmark table from rows of task status and token counts
  - codeatlas: ok, elapsed=156ms, precision@k=0.3333333333333333, recall@k=1.0
  - codeatlas_compact: ok, elapsed=133ms, precision@k=0.3333333333333333, recall@k=1.0
  - rg_terms: ok, elapsed=115ms, precision@k=0.3333333333333333, recall@k=1.0
  - rg_read: ok, elapsed=13ms, precision@k=0.0, recall@k=0.0
- toy-agent | natural_language | nl04-preserve-negative-cases | list task identifiers whose benchmark status is not ok so negative results remain visible
  - codeatlas: ok, elapsed=149ms, precision@k=0.3333333333333333, recall@k=1.0
  - codeatlas_compact: ok, elapsed=142ms, precision@k=0.3333333333333333, recall@k=1.0
  - rg_terms: ok, elapsed=124ms, precision@k=0.3333333333333333, recall@k=1.0
  - rg_read: ok, elapsed=14ms, precision@k=0.0, recall@k=0.0
- toy-agent | natural_language | nl05-stable-prefix-setting | find the configuration that keeps requests in stable prefix cache mode
  - codeatlas: ok, elapsed=148ms, precision@k=0.3333333333333333, recall@k=0.5
  - codeatlas_compact: ok, elapsed=139ms, precision@k=0.3333333333333333, recall@k=0.5
  - rg_terms: ok, elapsed=75ms, precision@k=0.6666666666666666, recall@k=1.0
  - rg_read: ok, elapsed=10ms, precision@k=0.0, recall@k=0.0
- toy-agent | natural_language | nl06-compact-semantic-view | explain where the fixture says the model should receive only a compact semantic view
  - codeatlas: ok, elapsed=130ms, precision@k=0.3333333333333333, recall@k=1.0
  - codeatlas_compact: ok, elapsed=130ms, precision@k=0.3333333333333333, recall@k=1.0
  - rg_terms: ok, elapsed=88ms, precision@k=0.3333333333333333, recall@k=1.0
  - rg_read: ok, elapsed=12ms, precision@k=0.0, recall@k=0.0
- workflow-kit | natural_language | nl07-local-validation-routing | choose the harness lane when a deterministic validation task can be checked locally under the policy budget
  - codeatlas: ok, elapsed=143ms, precision@k=0.3333333333333333, recall@k=0.5
  - codeatlas_compact: ok, elapsed=145ms, precision@k=0.3333333333333333, recall@k=0.5
  - rg_terms: ok, elapsed=156ms, precision@k=0.3333333333333333, recall@k=0.5
  - rg_read: ok, elapsed=16ms, precision@k=0.0, recall@k=0.0
- workflow-kit | natural_language | nl08-prefix-window-accounting | count stable prefix tokens separately from the dynamic tail before deciding whether cache reuse is possible
  - codeatlas: ok, elapsed=152ms, precision@k=0.3333333333333333, recall@k=0.5
  - codeatlas_compact: ok, elapsed=141ms, precision@k=0.3333333333333333, recall@k=0.5
  - rg_terms: ok, elapsed=164ms, precision@k=0.6666666666666666, recall@k=1.0
  - rg_read: ok, elapsed=14ms, precision@k=0.0, recall@k=0.0
- workflow-kit | natural_language | nl09-block-replacement-window | replace a known document block and create a compact neighborhood around the selected block
  - codeatlas: ok, elapsed=147ms, precision@k=0.3333333333333333, recall@k=0.5
  - codeatlas_compact: ok, elapsed=141ms, precision@k=0.3333333333333333, recall@k=0.5
  - rg_terms: ok, elapsed=130ms, precision@k=0.6666666666666666, recall@k=1.0
  - rg_read: ok, elapsed=13ms, precision@k=0.0, recall@k=0.0
- workflow-kit | natural_language | nl10-failure-category-jsonl | serialize benchmark rows as JSON lines while preserving the failure category for unsuccessful tasks
  - codeatlas: ok, elapsed=149ms, precision@k=0.3333333333333333, recall@k=0.5
  - codeatlas_compact: ok, elapsed=137ms, precision@k=0.3333333333333333, recall@k=0.5
  - rg_terms: ok, elapsed=164ms, precision@k=0.6666666666666666, recall@k=1.0
  - rg_read: ok, elapsed=14ms, precision@k=0.0, recall@k=0.0
