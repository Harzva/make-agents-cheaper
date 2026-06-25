# CodeAtlas Failure Taxonomy

Benchmark: `codeatlas-expanded-failure-taxonomy`

This artifact classifies weak or failed CodeAtlas outcomes from the exact-symbol, natural-language, find-related, and patch-localization slices. Labels are deterministic heuristics over safe query plans and result JSON; they are intended for paper boundary analysis, not as a replacement for human review.

## Summary

- Entries: 28
- Paper decision: CodeAtlas remains boundary-only for cost/latency; relation-aware find-related is a retrieval-quality positive signal.

### Label Counts

| Label | Count |
| --- | ---: |
| `broad_context_recovers_missing_paths` | 2 |
| `exact_grep_advantage` | 2 |
| `lexical_baseline_cleaner_ranking` | 13 |
| `lexical_baseline_higher_recall` | 1 |
| `local_index_query_overhead` | 19 |
| `missing_config_companion` | 3 |
| `missing_implementation` | 5 |
| `missing_test_companion` | 4 |
| `over_retrieval` | 18 |
| `patch_context_miss` | 2 |
| `relation_quality_positive` | 2 |
| `semantic_term_coverage_gap` | 5 |
| `serialization_overhead_after_compaction` | 24 |
| `under_retrieval` | 12 |

### Slice Counts

#### `exact_symbol`

| Label | Count |
| --- | ---: |
| `exact_grep_advantage` | 2 |
| `lexical_baseline_cleaner_ranking` | 3 |
| `local_index_query_overhead` | 6 |
| `missing_implementation` | 3 |
| `over_retrieval` | 1 |
| `serialization_overhead_after_compaction` | 2 |
| `under_retrieval` | 3 |

#### `find_related`

| Label | Count |
| --- | ---: |
| `lexical_baseline_cleaner_ranking` | 2 |
| `lexical_baseline_higher_recall` | 1 |
| `local_index_query_overhead` | 6 |
| `missing_config_companion` | 1 |
| `over_retrieval` | 5 |
| `relation_quality_positive` | 2 |
| `serialization_overhead_after_compaction` | 7 |
| `under_retrieval` | 1 |

#### `natural_language`

| Label | Count |
| --- | ---: |
| `lexical_baseline_cleaner_ranking` | 5 |
| `local_index_query_overhead` | 7 |
| `missing_config_companion` | 2 |
| `missing_implementation` | 2 |
| `missing_test_companion` | 2 |
| `over_retrieval` | 9 |
| `semantic_term_coverage_gap` | 5 |
| `serialization_overhead_after_compaction` | 10 |
| `under_retrieval` | 6 |

#### `patch_localization`

| Label | Count |
| --- | ---: |
| `broad_context_recovers_missing_paths` | 2 |
| `lexical_baseline_cleaner_ranking` | 3 |
| `missing_test_companion` | 2 |
| `over_retrieval` | 3 |
| `patch_context_miss` | 2 |
| `serialization_overhead_after_compaction` | 5 |
| `under_retrieval` | 2 |

## Aggregate Recall And Token Boundary

| Slice | Entries | Candidate R@k | Baseline R@k | Compact candidate tokens | Baseline tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| `exact_symbol` | 6 | 0.5833 | 0.8333 | 112.00 | 113.50 |
| `find_related` | 7 | 0.9286 | 0.8095 | 352.29 | 166.71 |
| `natural_language` | 10 | 0.7000 | 0.9500 | 200.90 | 110.80 |
| `patch_localization` | 5 | 0.8000 | 1.0000 | 320.40 | 157.20 |

## Per-Task Taxonomy

| Slice | Repo | Task | Labels | Candidate R@k | Baseline R@k | Missing paths |
| --- | --- | --- | --- | ---: | ---: | --- |
| `exact_symbol` | `toy-agent` | `q01-route-task` | `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `exact_symbol` | `toy-agent` | `q02-validate-patch` | `under_retrieval`, `missing_implementation`, `exact_grep_advantage`, `lexical_baseline_cleaner_ranking`, `local_index_query_overhead` | 0.5000 | 1.0000 | `src/toy_agent/patching.py` |
| `exact_symbol` | `toy-agent` | `q03-render-report` | `under_retrieval`, `missing_implementation`, `over_retrieval`, `exact_grep_advantage`, `lexical_baseline_cleaner_ranking`, `local_index_query_overhead` | 0.0000 | 1.0000 | `src/toy_agent/reporting.py` |
| `exact_symbol` | `toy-agent` | `q04-cache-mode-config` | `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `exact_symbol` | `toy-agent` | `q05-deterministic-offloading-docs` | `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `exact_symbol` | `toy-agent` | `q06-missing-symbol-negative` | `under_retrieval`, `missing_implementation`, `local_index_query_overhead` | 0.0000 | 0.0000 | `src/toy_agent/router.py` |
| `natural_language` | `toy-agent` | `nl01-harness-routing-decision` | `over_retrieval`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `natural_language` | `toy-agent` | `nl02-document-edit-validation` | `under_retrieval`, `missing_implementation`, `semantic_term_coverage_gap`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 0.5000 | 1.0000 | `src/toy_agent/patching.py` |
| `natural_language` | `toy-agent` | `nl03-markdown-metrics-table` | `over_retrieval`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `natural_language` | `toy-agent` | `nl04-preserve-negative-cases` | `over_retrieval`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `natural_language` | `toy-agent` | `nl05-stable-prefix-setting` | `under_retrieval`, `missing_implementation`, `over_retrieval`, `semantic_term_coverage_gap`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 0.5000 | 1.0000 | `src/toy_agent/router.py` |
| `natural_language` | `toy-agent` | `nl06-compact-semantic-view` | `over_retrieval`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `natural_language` | `workflow-kit` | `nl07-local-validation-routing` | `under_retrieval`, `missing_config_companion`, `over_retrieval`, `serialization_overhead_after_compaction` | 0.5000 | 0.5000 | `config/policy.toml` |
| `natural_language` | `workflow-kit` | `nl08-prefix-window-accounting` | `under_retrieval`, `missing_config_companion`, `over_retrieval`, `semantic_term_coverage_gap`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction` | 0.5000 | 1.0000 | `config/policy.toml` |
| `natural_language` | `workflow-kit` | `nl09-block-replacement-window` | `under_retrieval`, `missing_test_companion`, `over_retrieval`, `semantic_term_coverage_gap`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 0.5000 | 1.0000 | `tests/test_documents.py` |
| `natural_language` | `workflow-kit` | `nl10-failure-category-jsonl` | `under_retrieval`, `missing_test_companion`, `over_retrieval`, `semantic_term_coverage_gap`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction` | 0.5000 | 1.0000 | `tests/test_metrics.py` |
| `find_related` | `toy-agent` | `rel01-patch-validation-tests` | `over_retrieval`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `find_related` | `toy-agent` | `rel02-router-config-docs` | `over_retrieval`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `find_related` | `toy-agent` | `rel03-reporting-architecture` | `over_retrieval`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `find_related` | `toy-agent` | `rel04-init-export-implementations` | `serialization_overhead_after_compaction`, `relation_quality_positive` | 1.0000 | 0.6667 | none |
| `find_related` | `workflow-kit` | `rel05-planner-tests-policy` | `under_retrieval`, `missing_config_companion`, `over_retrieval`, `lexical_baseline_higher_recall`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 0.5000 | 1.0000 | `config/policy.toml` |
| `find_related` | `workflow-kit` | `rel06-documents-tests-docs` | `over_retrieval`, `serialization_overhead_after_compaction`, `local_index_query_overhead` | 1.0000 | 1.0000 | none |
| `find_related` | `workflow-kit` | `rel07-init-export-implementations` | `serialization_overhead_after_compaction`, `local_index_query_overhead`, `relation_quality_positive` | 1.0000 | 0.0000 | none |
| `patch_localization` | `toy-agent` | `patch01-unknown-block-validation` | `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction` | 1.0000 | 1.0000 | none |
| `patch_localization` | `toy-agent` | `patch02-cache-mode-routing` | `over_retrieval`, `serialization_overhead_after_compaction` | 1.0000 | 1.0000 | none |
| `patch_localization` | `workflow-kit` | `patch03-local-validation-lane` | `serialization_overhead_after_compaction` | 1.0000 | 1.0000 | none |
| `patch_localization` | `workflow-kit` | `patch04-jsonl-failure-category` | `under_retrieval`, `missing_test_companion`, `over_retrieval`, `patch_context_miss`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction`, `broad_context_recovers_missing_paths` | 0.5000 | 1.0000 | `tests/test_metrics.py` |
| `patch_localization` | `workflow-kit` | `patch05-document-block-guard` | `under_retrieval`, `missing_test_companion`, `over_retrieval`, `patch_context_miss`, `lexical_baseline_cleaner_ranking`, `serialization_overhead_after_compaction`, `broad_context_recovers_missing_paths` | 0.5000 | 1.0000 | `tests/test_documents.py` |
