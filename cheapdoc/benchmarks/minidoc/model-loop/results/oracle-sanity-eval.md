# Cheapdoc Model Edit Evaluation

Schema: `agentcheaper.cheapdoc_model_edit_eval.v1`
Run type: `oracle_sanity`
Evidence level: `sanity_only_not_model_evidence`
Prompt pack: `cheapdoc/benchmarks/minidoc/model-loop/prompts/minidoc-model-edit-prompts.jsonl`
Responses: `cheapdoc/benchmarks/minidoc/model-loop/samples/oracle-sanity-responses.jsonl`

## Aggregate

| Model | Representation | Responses | Edit success | Success rate | JSON parse | Patch valid | Mean total tokens | Mean latency ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| oracle-sanity-not-a-model | candidate_patch | 2 | 2 | 1.0 | 1.0 | 1.0 | 192 | 0.0 |
| oracle-sanity-not-a-model | full_json_ast_patch | 2 | 2 | 1.0 | 1.0 | 1.0 | 451 | 0.0 |

## Rows

| Prompt | Model | Representation | Success | Failure | Prompt tokens | Completion tokens | Latency ms |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| agent-cost-note__edit-b3__candidate_patch | oracle-sanity-not-a-model | candidate_patch | True | ok | 159 | 45 | 0.0 |
| agent-cost-note__edit-b3__full_json_ast_patch | oracle-sanity-not-a-model | full_json_ast_patch | True | ok | 404 | 45 | 0.0 |
| release-checklist__edit-b5__candidate_patch | oracle-sanity-not-a-model | candidate_patch | True | ok | 138 | 42 | 0.0 |
| release-checklist__edit-b5__full_json_ast_patch | oracle-sanity-not-a-model | full_json_ast_patch | True | ok | 411 | 42 | 0.0 |

## Interpretation

This file is evaluator sanity evidence only; it validates patch extraction, application, and scoring, but it is not a model-in-the-loop result.
