# Live Code Repair Matrix Claim Boundary

Run: `20260625T010000Z-live-repair-v1`

Matrix shape: task x arm x model x repeat =
`2 x 2 x 1 x 1` for the first live repair slice.

Quality gate: 0/1 live repair cells passed; 0/1 provider cost observed; 1/1 unrelated-change guards passed

Score: 0.0 / 100, status: `blocked`.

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
