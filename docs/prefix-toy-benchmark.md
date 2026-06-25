# Prefix Toy Benchmark

Manifest: `examples/prefix-toy/manifest.json`

This is a request-shape mechanism benchmark. It compares two repeated request fixtures under a dynamic-first baseline and a stable-first cache-friendly layout, then measures longest common prefix length. It is not provider cached-token or billing evidence.

| Case | Baseline reusable prefix | Cache-friendly reusable prefix | Protected prefix | Gain | Target | Status |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| git status before repo rules | 16 tok | 143 tok | 127 tok | 8.9x | 8.0x | PASS |
| bridge timestamp before policy | 13 tok | 142 tok | 129 tok | 10.9x | 10.0x | PASS |
| IDE diagnostics before tools | 11 tok | 121 tok | 110 tok | 11.0x | 10.0x | PASS |

Summary: average gain 10.3x, min 8.9x, max 11.0x.

Guardrail: this supports the prefix mechanism only. The paper-facing savings claim should still use provider-reported cached and uncached input tokens plus task validation.
