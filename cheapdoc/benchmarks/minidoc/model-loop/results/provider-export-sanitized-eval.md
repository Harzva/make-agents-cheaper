# Cheapdoc Model Edit Evaluation

Schema: `agentcheaper.cheapdoc_model_edit_eval.v1`
Run type: `external_model`
Evidence level: `sanity_only_not_model_evidence`
Prompt pack: `cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl`
Responses: `cheapdoc/benchmarks/minidoc/model-loop/results/provider-export-sanitized-normalized.jsonl`

## Aggregate

| Model | Representation | Responses | Edit success | Success rate | JSON parse | Patch valid | Mean total tokens | Mean latency ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| sample-anthropic-style | candidate_patch | 1 | 1 | 1.0 | 1.0 | 1.0 | 180 | 1002.2 |
| sample-chat-model | candidate_patch | 1 | 1 | 1.0 | 1.0 | 1.0 | 204 | 812.4 |
| sample-direct-normalized | full_json_ast_patch | 1 | 1 | 1.0 | 1.0 | 1.0 | 453 | 1044.9 |
| sample-responses-model | full_json_ast_patch | 1 | 1 | 1.0 | 1.0 | 1.0 | 449 | 921.7 |

## Rows

| Prompt | Model | Representation | Success | Failure | Prompt tokens | Completion tokens | Latency ms |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| agent-cost-note__edit-b3__candidate_patch | sample-chat-model | candidate_patch | True | ok | 159 | 45 | 812.4 |
| agent-cost-note__edit-b3__full_json_ast_patch | sample-responses-model | full_json_ast_patch | True | ok | 404 | 45 | 921.7 |
| release-checklist__edit-b5__candidate_patch | sample-anthropic-style | candidate_patch | True | ok | 138 | 42 | 1002.2 |
| release-checklist__edit-b5__full_json_ast_patch | sample-direct-normalized | full_json_ast_patch | True | ok | 411 | 42 | 1044.9 |

## Interpretation

This file is evaluator sanity evidence only; it validates patch extraction, application, and scoring, but it is not a model-in-the-loop result.
