# Contributing to CodeAtlas

Thanks for helping us build CodeAtlas. We prefer small, executable changes with clear acceptance.

## Workflow (ROADMAP-first)

Before starting any task, follow the roadmap and pick the quarter/subtask you are working on:
- Read [docs/ROADMAP.md](./docs/ROADMAP.md)
- Open the corresponding quarter doc
- Implement one referenced subtask at a time

## Quick local bootstrap

New contributors should run:

```bash
make setup && make smoke
```

or

```bash
just setup && just smoke
```

If `codeatlas` CLI is still not on PATH, commands in helpers automatically fallback to `python -m codeatlas`.

For release validation, always run one of:

```bash
make release DRY_RUN=true
```

or

```bash
just release DRY_RUN=true
```

## Pre-merge checks

Every task should include the command output for:
- `make doctor`
- `make smoke`

If a task touches build/release process, include:
- `make release` 或 `just release`

## Task quality

- Every accepted PR should update roadmap state (if needed):
  - `docs/ROADMAP.md`
  - relevant quarter doc (`docs/roadmap/Q*-20XX-*.md`)
  - referenced subtask document
- Keep command outputs and troubleshooting guidance stable and readable for beginners.
