# Cache Fixture V2

This is a small Rust fixture for real coding-agent cache-hit experiments.

It intentionally starts with only a minimal CSV summarizer. Each task in the V2 suite asks the agent to add one realistic capability and then run the matching validation command.

## Current Command

```bash
cargo run --quiet -- summarize examples/basic.csv
```

Input CSV format:

```text
project,input_tokens,cached_input_tokens,output_tokens,success
```
