# CodeAtlas Roadmap (Execution Edition)

## Vision
CodeAtlas is a small, practical product roadmap: improve context-search throughput, save tokens, and make onboarding friction nearly zero for new users.  
Execution principle: **every quarter has visible milestones, owners, and explicit acceptance criteria**, and each milestone is backed by command-driven checks (`make` / `just`).
Last update: 2026-05-28

## Current cadence
- **Q3 2026:** Bootstrapping（基础版稳定）
- **Q4 2026:** Hardening（交付与定位）
- **Q1 2027:** Adoption（小白上手）
- **Q2 2027:** Scale（开源传播）
- **Q3 2027:** Rust Binary Track 1.0（Foundation→Parity）
- **Q4 2027:** Rust Binary GA（分发与迁移）
- **Platform:** Agent CLI Platform（持续）

## Quarterly plan

| Quarter | Owner | Theme | Deliverables | Acceptance |
|---|---|---|---|---|
| Q3-2026 | Project Maintainer | Foundation 1.0 | `Makefile`, `justfile`, `docs/roadmap/Q3-2026-Foundation.md`, subtasks | New member can run `make setup && make smoke` |
| Q4-2026 | Core Engineer | Stability 2.0 | `release` hardening, diagnostics, regression checks | `make smoke && make release DRY_RUN=true` |
| Q1-2027 | Docs & DX | Adoption 2.0 | Onboarding playbooks and cheat sheets | Clone to smoke in <=10 minutes |
| Q2-2027 | Product Lead | Scale 2.0 | Templates, release docs, contribution flow | One task can be independently claimed and finished |
| Q3-2027 | Core Engineer + Product Lead | Rust Binary Track 1.0 | Rust Foundation/Parity/Distribution 实施与回归报告 | Rust 版本可在 `make`/`just` 下进行 dual-run，并通过性能门禁 |
| Q4-2027 | Project Maintainer | Rust Binary GA | `codeatlas-rs` 分发与用户迁移链路 | Rust 成为推荐路径，Python 保持 24h 回退能力 |

## Platform plan

### Agent CLI Platform

- 说明：见 [agent-cli-platform-roadmap.md](./roadmap/agent-cli-platform-roadmap.md)
- 当前建议：先固定 CLI 契约与稳定性，在 Rust 轨道下推进分阶段替换并保留回退。  
- 下一步执行请看 [agent-cli-platform-next-phase.md](./roadmap/agent-cli-platform-next-phase.md)  
- 更具体的应用化计划请看 [agent-cli-platform-agent-app-roadmap.md](./roadmap/agent-cli-platform-agent-app-roadmap.md)
- Rust 二进制长期路线请看 [agent-cli-platform-rust-binary-roadmap.md](./roadmap/agent-cli-platform-rust-binary-roadmap.md)

## Quarter docs
- [Q3 2026 Foundation](./roadmap/Q3-2026-Foundation.md)
- [Q4 2026 Stability](./roadmap/Q4-2026-Stability.md)
- [Q1 2027 Growth](./roadmap/Q1-2027-Growth.md)
- [Q2 2027 Scale](./roadmap/Q2-2027-Scale.md)
- [Agent CLI Platform](./roadmap/agent-cli-platform-roadmap.md)
- [Agent CLI Platform Next Phase](./roadmap/agent-cli-platform-next-phase.md)
- [Agent CLI Platform App Runtime (vNext)](./roadmap/agent-cli-platform-agent-app-roadmap.md)
- [Agent CLI Platform Rust Binary Roadmap](./roadmap/agent-cli-platform-rust-binary-roadmap.md)

## Subtask index
- [ops-bootstrapping](./roadmap/subtasks/ops-bootstrapping.md)
- [map-search-quality](./roadmap/subtasks/map-search-quality.md)
- [agent-experience](./roadmap/subtasks/agent-experience.md)
- [release-automation](./roadmap/subtasks/release-automation.md)
- [agent-cli-platform-contract](./roadmap/subtasks/agent-cli-platform-contract.md)
- [agent-cli-platform-performance-baseline](./roadmap/subtasks/agent-cli-platform-performance-baseline.md)
- [agent-cli-platform-language-option](./roadmap/subtasks/agent-cli-platform-language-option.md)
- [agent-cli-platform-agent-app-runtime](./roadmap/subtasks/agent-cli-platform-agent-app-runtime.md)
- [rust-bootstrap](./roadmap/subtasks/rust-bootstrap.md)
- [rust-performance-gate](./roadmap/subtasks/rust-performance-gate.md)
- [rust-platform-contract-freeze](./roadmap/subtasks/rust-platform-contract-freeze.md)
- [rust-native-foundation-phase1](./roadmap/subtasks/rust-native-foundation-phase1.md)
- [rust-distribution-ga](./roadmap/subtasks/rust-distribution-ga.md)

## 参考文档
- [CLI 契约 v1](./contracts/cli_json_schema_v1.md)
- [性能基线说明](./ops/perf-baseline.md)

## Operating rules
1. Execute only from this roadmap: read quarter doc → pick referenced subtask → run related `make`/`just` command.
2. Every task claims at least one acceptance criterion before starting and one evidence item when finished.
3. No major change can skip smoke check.
4. Roadmap updates happen with the same PR as quarter-delivery work.
5. Command-path parity is mandatory: `Makefile` and `justfile` should remain equivalent by behavior and naming.
