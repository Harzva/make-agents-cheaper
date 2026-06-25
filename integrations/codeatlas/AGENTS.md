## Code Search

Use `codeatlas` to get a compact code map first, then fetch minimal snippets instead of grepping through full files.

### CodeAtlas commands

```bash
codeatlas map .
codeatlas diff --base HEAD~1
codeatlas search "authentication flow" . --content all
codeatlas search "save model" . --content config
codeatlas search "learning rate schedule" . --top-k 10
codeatlas find-related src/model.py 42 . --top-k 6
```

### Path and scope defaults

- Query command defaults to searching code only.
- Use `--content docs` for markdown/text prose.
- Use `--content config` for yaml/toml/json configuration.
- Use `--content all` to search code, docs, and config in one pass.

### If `codeatlas` not on PATH

Use:

```bash
uvx --from "codeatlas[mcp]" codeatlas search "..." .
```

### Sub-agent bootstrap

```bash
codeatlas init --agent claude
```
