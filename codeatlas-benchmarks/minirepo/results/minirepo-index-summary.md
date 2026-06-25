# CodeAtlas Index Build Summary

Benchmark: `codeatlas-index-build-latency`

This artifact extracts CodeAtlas map/index build latency from the safe benchmark result JSON files. The benchmark runner builds or updates the map once per repository, then records the same `map_stage` for every task in that repository. This report therefore uses repo-level build entries and reports an amortized per-task value separately.

## Aggregate

- Repo build entries: 7
- Tasks covered: 28
- Mean map elapsed: 142.86 ms
- Median map elapsed: 142.00 ms
- Max map elapsed: 155.00 ms
- Mean amortized map elapsed per task: 40.89 ms
- Boundary: Map/index build time is measured once per repo per benchmark run and should be amortized separately from query latency.

## By Slice

| Slice | Repos | Tasks | Mean map ms | Median map ms | Max map ms | Mean amortized map/task ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `exact_symbol` | 1 | 6 | 130.00 | 130.00 | 130.00 | 21.67 |
| `find_related` | 2 | 7 | 143.00 | 143.00 | 145.00 | 41.79 |
| `natural_language` | 2 | 10 | 146.50 | 146.50 | 155.00 | 30.17 |
| `patch_localization` | 2 | 5 | 145.50 | 145.50 | 149.00 | 60.33 |

## Repo Entries

| Slice | Repo | Tasks | Files | Map status | Map elapsed ms | Amortized map/task ms |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| `exact_symbol` | `toy-agent` | 6 | 9 | ok | 130 | 21.67 |
| `natural_language` | `toy-agent` | 6 | 9 | ok | 155 | 25.83 |
| `natural_language` | `workflow-kit` | 4 | 13 | ok | 138 | 34.50 |
| `find_related` | `toy-agent` | 4 | 9 | ok | 141 | 35.25 |
| `find_related` | `workflow-kit` | 3 | 13 | ok | 145 | 48.33 |
| `patch_localization` | `toy-agent` | 2 | 9 | ok | 142 | 71.00 |
| `patch_localization` | `workflow-kit` | 3 | 13 | ok | 149 | 49.67 |
