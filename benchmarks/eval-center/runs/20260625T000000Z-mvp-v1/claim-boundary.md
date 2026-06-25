# AgentCheaper Eval Center MVP Claim Boundary

Run: `20260625T000000Z-mvp-v1`

This MVP run is a no-model local evidence replay. It upgrades `code-repair` and
`agentic-cost` from missing to evidence-bearing boundary rows, but it does not
claim full live model-in-loop repair or broad provider cost savings.

## What This Supports

- Prefix-cache has three live accounting replay cells from the fixed diagnostic.
- CodeAtlas retrieval has three local minirepo retrieval cells.
- CheapDoc has three deterministic compact-view patch cells.
- Code repair has local context and executable repair-harness evidence.
- Agentic cost has a bounded composite score from live prefix accounting plus
  local token/cost proxies.

## What Remains Deferred

- Ponytail-style live task x arm x model x repeat matrix.
- Model-generated code repair success rate.
- Provider-billed cost and latency for retrieval, CheapDoc, and repair cells.
- External baseline runs for Semble and Headroom.
