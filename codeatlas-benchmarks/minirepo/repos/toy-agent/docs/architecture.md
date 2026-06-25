# Architecture

The toy agent separates deterministic offloading from model-side semantic work.

Deterministic offloading covers routing, patch validation, report rendering, and
small retrieval views. The model should only receive the compact semantic view
needed for the task.
