# Live Code Repair Matrix Claim Boundary

Run: `20260625T030000Z-live-repair-deepseek-tooluse-v1`

Matrix shape: task x arm x model x repeat =
`2 x 2 x 1 x 1` for the first live repair slice.

Quality gate: 4/4 live repair cells passed; 4/4 provider cost observed; 4/4 unrelated-change guards passed

Score: 88.0 / 100, status: `supported_narrowly`.

## Supports

- Provider-billed cost and latency are recorded for live Claude Code repair cells.
- Each measured cell runs the task validation command after the model edit.
- Diff LOC and unrelated-change guard are recorded from git state.
- Raw provider JSON is stored privately and linked by SHA-256 hash only.

## Does Not Yet Support

- Broad repair claims beyond two small Rust fixture tasks.
- Multi-model or multi-repeat statistical claims.
- SWE-bench-scale repository repair.
- Public release of raw provider JSON or full prompts.
