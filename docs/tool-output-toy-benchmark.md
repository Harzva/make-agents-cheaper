# Tool-Output Toy Benchmark

Manifest: `examples/tool-output/manifest.json`

This is an RTK-style text-reduction benchmark. It compares raw tool stdout/stderr fixtures with compact equivalents before they enter an agent context. It is not provider cached-token or billing evidence.

| Case | Raw bytes | Compact bytes | Raw est. tokens | Compact est. tokens | Savings | Target | Status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| git status dirty repo | 1806 | 296 | 452 | 74 | 83.6% | 70% | PASS |
| cargo test success | 1320 | 104 | 330 | 26 | 92.1% | 80% | PASS |
| cargo test failure | 1864 | 189 | 466 | 48 | 89.9% | 80% | PASS |
| rg many matches | 2546 | 174 | 637 | 44 | 93.2% | 75% | PASS |

Summary: average savings 89.7%, min 83.6%, max 93.2%.

Guardrail: this supports a tool-output evidence line only. The prefix-cache evidence line should continue to use provider-reported cached and uncached input tokens.
