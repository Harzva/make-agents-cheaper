# Subtask: Rust Contract Freeze

Owner: Core Engineer + QA  
Last update: 2026-05-28

## 目标

- 冻结 Rust 与 Python 的对外契约，定义何时可切换命令主路由。
- 统一失败与回退行为，避免双栈行为差异导致 agent 执行抖动。

## 交付项

- 明确 `codeatlas-rs` 与 `codeatlas` 的最小公共命令集合：
  - `search`, `find-related`, `map`, `diff`, `init`, `mcp`
- 完成以下契约清单（v1）：
  - `--json` 字段：`status/command/schema_version/elapsed_ms/data`
  - 错误码与 stderr 输出分离约定
  - 缓存路径与 `schema_version` / `repo_fingerprint` 兼容
- 建立双栈回退约定：
  - Rust 失败后自动提示 Python fallback 命令；
  - 同步在 README 与脚本里。

## Definition of Done

- 更新一条可执行规则清单到 `docs/contracts/cli_json_schema_v1.md`
- 提交对账脚本输出字段包含 `schema_version` 与 `repo_fingerprint`
- `tests/test_cli_contract.py` 可覆盖 Rust 回退场景（可通过最小 mock/文档约束）

## 验收标准

- 新增场景下，Rust 与 Python 的 `status`, `result_count`, `top_k`, `command` 解析一致；
- 任一命令失败时可复用统一错误提示并给出下一步动作。
