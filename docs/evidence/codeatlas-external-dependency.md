# CodeAtlas External Dependency

Status: public-core release mode.

The first AgentCheaper paper companion release does not include `CodeAtlas/`
source because the current checkout has no `CodeAtlas/` license file. The public
package still includes the safe CodeAtlas benchmark surface:

- fixture repositories under `codeatlas-benchmarks/minirepo/repos/`;
- query plans under `codeatlas-benchmarks/minirepo/`;
- safe result JSON/CSV/Markdown artifacts under
  `codeatlas-benchmarks/minirepo/results/`;
- analysis scripts for failure taxonomy, index/build accounting, dashboard,
  paper tables, and paper figures.

## Full Rerun

To rerun CodeAtlas retrieval itself, use an independently licensed CodeAtlas
checkout:

```bash
python3 roadmap/analysis/scripts/run_codeatlas_external_benchmark.py \
  --root . \
  --codeatlas-root /path/to/CodeAtlas \
  --slice all
```

Use `--dry-run` to print the exact slice commands:

```bash
python3 roadmap/analysis/scripts/run_codeatlas_external_benchmark.py \
  --root . \
  --codeatlas-root /path/to/CodeAtlas \
  --slice all \
  --dry-run
```

## Artifact-Only Validation

Without a CodeAtlas checkout, readers can still validate the paper-facing
artifact chain:

```bash
python3 roadmap/analysis/scripts/build_codeatlas_failure_taxonomy.py --root .
python3 roadmap/analysis/scripts/build_codeatlas_index_summary.py --root .
python3 roadmap/analysis/scripts/build_evidence_dashboard.py --root .
python3 roadmap/analysis/scripts/build_paper_tables.py \
  --dashboard roadmap/analysis/evidence-dashboard.json \
  --out-dir roadmap/analysis/paper-tables \
  --latex-out paper/generated/evidence_table.tex \
  --latex-claims-out paper/generated/claim_status_table.tex
```

## Claim Boundary

Current CodeAtlas evidence is mixed or boundary-only for cost/latency. The
external-dependency mode is a release packaging decision, not a positive
retrieval-savings claim.
