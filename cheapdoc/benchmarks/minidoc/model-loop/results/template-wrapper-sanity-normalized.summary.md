# Cheapdoc Provider Export Normalization

Schema: `agentcheaper.cheapdoc_provider_export_normalization.v1`
Input: `private/cheapdoc-model-loop/template-wrapper-sanity-2026-05-31/raw-provider-export.jsonl`
Output: `cheapdoc/benchmarks/minidoc/model-loop/results/template-wrapper-sanity-normalized.jsonl`
Rows read: 4
Rows written: 4
Rows skipped: 0
Prompt validation: True

## Boundary

The normalized JSONL preserves only prompt id, model id, model text, optional token counts, optional latency, and run id. Keep raw provider exports private unless separately reviewed and redacted.
