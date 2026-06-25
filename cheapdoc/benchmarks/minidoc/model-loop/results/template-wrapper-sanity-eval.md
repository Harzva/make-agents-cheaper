# Cheapdoc Model Edit Evaluation

Schema: `agentcheaper.cheapdoc_model_edit_eval.v1`
Run type: `external_model`
Evidence level: `sanity_only_not_model_evidence`
Prompt pack: `cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl`
Responses: `cheapdoc/benchmarks/minidoc/model-loop/results/template-wrapper-sanity-normalized.jsonl`

## Aggregate

| Model | Representation | Responses | Edit success | Success rate | JSON parse | Patch valid | Mean total tokens | Mean latency ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| template-wrapper-not-a-model | candidate_patch | 2 | 2 | 1.0 | 1.0 | 1.0 | 202.5 | 0.0043 |
| template-wrapper-not-a-model | full_json_ast_patch | 2 | 2 | 1.0 | 1.0 | 1.0 | 461.5 | 0.0033 |

## Rows

| Prompt | Model | Representation | Success | Failure | Prompt tokens | Completion tokens | Latency ms |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| agent-cost-note__edit-b3__candidate_patch | template-wrapper-not-a-model | candidate_patch | True | ok | 159 | 56 | 0.0051 |
| agent-cost-note__edit-b3__full_json_ast_patch | template-wrapper-not-a-model | full_json_ast_patch | True | ok | 404 | 56 | 0.0032 |
| release-checklist__edit-b5__candidate_patch | template-wrapper-not-a-model | candidate_patch | True | ok | 138 | 52 | 0.0034 |
| release-checklist__edit-b5__full_json_ast_patch | template-wrapper-not-a-model | full_json_ast_patch | True | ok | 411 | 52 | 0.0033 |

## Interpretation

This file is evaluator sanity evidence only; it validates patch extraction, application, and scoring, but it is not a model-in-the-loop result.
