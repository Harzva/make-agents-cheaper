# Agent Cost Note

Agent systems often send verbose context to the model even when much of that context has deterministic structure.

The key idea is not to make the model intrinsically faster. The key idea is to reduce the amount of structure the model must read or write.

For document workflows, the harness can keep a JSON AST, extract a compact block view, ask the model for a small patch, and render HTML locally.

This should be evaluated with token counts, latency, patch validity, render fidelity, and task success.
