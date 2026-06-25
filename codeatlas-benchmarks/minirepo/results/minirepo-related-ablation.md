# CodeAtlas Ablation Benchmark

Generated at: 2026-05-31T04:14:19.103432+00:00

- total tasks: 7
- completed: 7

## Baseline Coverage

- codeatlas: error:0, ok:0, unavailable:0
- codeatlas_compact: error:0, ok:0, unavailable:0
- codeatlas_related: error:0, ok:7, unavailable:0
- codeatlas_related_compact: error:0, ok:7, unavailable:0
- rg_read: error:0, ok:0, unavailable:0
- rg_terms: error:0, ok:7, unavailable:0
- full_context: error:0, ok:0, unavailable:0
- mcp_code_graph: error:0, ok:0, unavailable:0
- codegraphcontext: error:0, ok:0, unavailable:0

## Results
- toy-agent | find_related | rel01-patch-validation-tests | tests that import and exercise patch validation behavior
  - codeatlas_related: ok, elapsed=133ms, precision@k=0.2, recall@k=1.0
  - codeatlas_related_compact: ok, elapsed=136ms, precision@k=0.2, recall@k=1.0
  - rg_terms: ok, elapsed=76ms, precision@k=0.2, recall@k=1.0
- toy-agent | find_related | rel02-router-config-docs | configuration and architecture docs that describe deterministic routing tools
  - codeatlas_related: ok, elapsed=142ms, precision@k=0.4, recall@k=1.0
  - codeatlas_related_compact: ok, elapsed=133ms, precision@k=0.4, recall@k=1.0
  - rg_terms: ok, elapsed=99ms, precision@k=0.5, recall@k=1.0
- toy-agent | find_related | rel03-reporting-architecture | architecture document that names report rendering as deterministic offloading
  - codeatlas_related: ok, elapsed=140ms, precision@k=0.2, recall@k=1.0
  - codeatlas_related_compact: ok, elapsed=136ms, precision@k=0.2, recall@k=1.0
  - rg_terms: ok, elapsed=90ms, precision@k=0.2, recall@k=1.0
- toy-agent | find_related | rel04-init-export-implementations | implementation files re-exported from package init for route task validate patch and render report
  - codeatlas_related: ok, elapsed=131ms, precision@k=0.6, recall@k=1.0
  - codeatlas_related_compact: ok, elapsed=134ms, precision@k=0.6, recall@k=1.0
  - rg_terms: ok, elapsed=156ms, precision@k=0.4, recall@k=0.6666666666666666
- workflow-kit | find_related | rel05-planner-tests-policy | tests and policy config that exercise deterministic local validation routing
  - codeatlas_related: ok, elapsed=134ms, precision@k=0.2, recall@k=0.5
  - codeatlas_related_compact: ok, elapsed=139ms, precision@k=0.2, recall@k=0.5
  - rg_terms: ok, elapsed=110ms, precision@k=0.4, recall@k=1.0
- workflow-kit | find_related | rel06-documents-tests-docs | tests and operations docs for document block replacement and compact context windows
  - codeatlas_related: ok, elapsed=135ms, precision@k=0.4, recall@k=1.0
  - codeatlas_related_compact: ok, elapsed=138ms, precision@k=0.4, recall@k=1.0
  - rg_terms: ok, elapsed=136ms, precision@k=0.4, recall@k=1.0
- workflow-kit | find_related | rel07-init-export-implementations | implementation files re-exported from workflow kit package init
  - codeatlas_related: ok, elapsed=145ms, precision@k=0.8, recall@k=1.0
  - codeatlas_related_compact: ok, elapsed=141ms, precision@k=0.8, recall@k=1.0
  - rg_terms: ok, elapsed=103ms, precision@k=0.0, recall@k=0.0
