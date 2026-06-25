# Subtask: rust-bootstrap

Owner: Core Engineer  
Last update: 2026-05-28

## 目标

建立 Rust 原生 CLI 的最小可运行版本，先覆盖 `map` 与 `search`，并确保输出与 Python 主线兼容，为后续 `diff`、分发与性能门禁打底。

## 交付范围

- 在仓库创建 Rust 开发骨架（独立可构建）：
  - `codeatlas-rs/` 目录；
  - `codeatlas-rs/Cargo.toml` 与 `codeatlas-rs/src/main.rs`；
  - 通用 CLI 参数解析与 `map/search/init` 命令骨架；
- 实现最小索引能力：
  - 目录遍历 + `.gitignore` / `.codeatlasignore` 处理；
  - `code`、`docs`、`config` 内容扫描；
  - 正则提取符号（`def/class/function` 风格）并写入本地缓存 schema；
- 输出层：
  - 对 `--json` 响应字段实现 `command/status/schema_version/elapsed_ms/data` 基本闭环；
  - 与 Python `codeatlas` 命令返回格式字段名和类型兼容；
- 兼容与回退：
  - 缺少参数/配置时给出清晰错误并保留可复现日志；
  - 约定回退到 Python 命令路径的开关与文档说明。

## 输出与验收

- 必须满足：
  - `cargo build -p codeatlas-rs` 可成功；
  - `codeatlas-rs map . --json` 能输出合法 JSON；
  - `codeatlas-rs search "auth" . --content all --top-k 5 --json` 返回合法 payload；
  - 与 Python 运行方式共存，不破坏现有 `codeatlas` 命令行为；
- 风险边界：
  - 初版不要求与 Python 100% 一致；
  - 但关键字段（`status`、`command`、`data`）必须存在，且命令失败返回非零状态码。

## 依赖

- 已有 Python 契约文档与 map/search 命令最小实现；
- `agent-cli-platform-contract` 子任务。

## 交付清单

- [ ] 新建 Rust 子项目与构建配置；
- [ ] 完成 `map/search` 的 CLI 子命令；
- [ ] 增加 `.codeatlas/cache/map.json` 的写入/读取；
- [ ] 新增兼容性验证脚本/说明；
- [ ] 在 `README` 增加 Rust 二进制入口说明（可选路径）。

## Definition of Done

- `make smoke` 仍可复用现有 Python 路线；
- Rust PoC 在最小仓库上稳定运行；
- 任务记录在 roadmap 对应任务表填充完成并提交证据。

## 当前进展（已完成）

- 已实现 `codeatlas-rs` PoC（`map/search`）；
- 输出对齐到 Python 契约 `schema_version/command/status/data`;
- 在 `tests/test_rust_poc_smoke.py` 中新增最小闭环验证。
