# Subtask: Rust Native Foundation Phase 1

Owner: Core Engineer  
Last update: 2026-05-28

## 目标

- 从 PoC 跳到可发布的基础版本，覆盖 `map/search/diff/init` 的 CLI 路径与 `--json` 契约。
- 建立最小可执行交付链，支持 `make rust-smoke`。

## 交付项

- 扩展 `codeatlas-rs/src/main.rs`：
  - `diff` 与 `init` 命令骨架；
  - `--content` 过滤（code/docs/config/all）；
  - 命中缓存时命中率和耗时埋点。
- 新增 `scripts/rust_smoke_check.py`：
  - 在临时仓库中执行 `cargo run -- map/search/diff`；
  - 断言 JSON payload 可解析且字段完整。
- 与 `Makefile` 新增：
  - `make rust-smoke`
  - `make dual-smoke`（Python + Rust）。

## Definition of Done

- `make rust-smoke` 一次成功；
- `map/search/diff` 至少每条命令 1 次成功执行并返回合法 JSON；
- 与 Python 的 `code`/`docs`/`config` 内容范围行为不冲突。

## 验收标准

- `codeatlas-rs` 可单独构建并通过 smoke；
- 回归场景中 Rust 命令失败不阻塞 Python 主流程；
- 输出 schema 已被 doc/脚本可解析。
