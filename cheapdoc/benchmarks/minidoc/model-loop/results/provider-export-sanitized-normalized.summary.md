# Cheapdoc Provider Export Normalization

Schema: `agentcheaper.cheapdoc_provider_export_normalization.v1`
Input: `cheapdoc/benchmarks/minidoc/model-loop/samples/provider-export-sanitized-sample.jsonl`
Output: `cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-normalized.jsonl`
Rows read: 4
Rows written: 4
Rows skipped: 0
Prompt validation: True

## Boundary

The normalized JSONL preserves only prompt id, model id, model text, optional token counts, optional latency, and run id. Keep raw provider exports private unless separately reviewed and redacted.
