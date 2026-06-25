# Cheapdoc Minidoc Summary

Benchmark: `cheapdoc-minidoc-v0`

## Fixture Representations

| Fixture | Blocks | Raw HTML | Markdown | JSON AST | Compact View | HTML Parse ms | MD Parse ms | Blocks Match |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| agent-cost-note | 5 | 329 | 103 | 272 | 118 | 0.5062 | 0.039 | True |
| release-checklist | 6 | 258 | 85 | 285 | 103 | 0.2062 | 0.0183 | True |

## Patch Tasks

| Fixture | Task | Kind | Valid | Reason | Candidate Tokens | vs HTML | vs MD | Patch ms |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| agent-cost-note | edit-b3 | edit_paragraph | True | ok | 88 | 0.2675 | 0.8544 | 0.0124 |
| agent-cost-note | invalid-missing-block | negative_invalid_patch | False | missing_block | 38 | 0.1155 | 0.3689 | 0.0028 |
| release-checklist | edit-b5 | edit_paragraph | True | ok | 69 | 0.2674 | 0.8118 | 0.0092 |

## Provider Tokenizer Aggregate

- Provider tokenizer: `tiktoken:o200k_base`
- Mean candidate/raw HTML provider-token ratio: 0.2081
- Mean candidate/Markdown provider-token ratio: 0.5594

| Fixture | Task | Candidate Provider Tokens | vs HTML | vs MD |
| --- | --- | ---: | ---: | ---: |
| agent-cost-note | edit-b3 | 78 | 0.2756 | 0.7429 |
| agent-cost-note | invalid-missing-block | 27 | 0.0954 | 0.2571 |
| release-checklist | edit-b5 | 59 | 0.2532 | 0.6782 |

## Aggregate

- Valid patches: 2 / 3
- Mean candidate/raw HTML token ratio: 0.2168
- Mean candidate/Markdown token ratio: 0.6784
- Mean local patch time ms: 0.0081

Negative patches are kept in the denominator because invalid structured edits are part of the benchmark boundary.
