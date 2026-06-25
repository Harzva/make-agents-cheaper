# Agent CLI 平台路线

Last update: 2026-05-28

## 1. 目标

把 `codeatlas` / `semble` 打造成“agent-first CLI”：
- 命令行为稳定、可复现、对 agents 容易消费；
- 先优化“输出契约”和“执行一致性”，以 Rust PoC 与契约并行驱动语言重写优先级；
- 保持当前 Python 实现可运行的同时，为 Go/Rust 扩展预留清晰替换边界。

## 2. 当前判断（结论）

- 结论：PoC 已验证，进入 Rust 轨道并行主线，Python 保持后备运行。
  - 以 CLI 契约稳定为先；
  - 优先用 Rust 提升 `map/search/diff` 路径性能；
  - 同步修好缓存、错误码、降级和排障体验；
  - 文档与命令栈保持 `make/just` 一致（含新增 `rust-*` 命令）。
- 新一轮执行动作请参见：[agent-cli-platform-agent-app-roadmap.md](./agent-cli-platform-agent-app-roadmap.md)。
- 代理端 JSON 契约定义：[../contracts/cli_json_schema_v1.md](../contracts/cli_json_schema_v1.md)
- 触发条件：当满足任一下列“红线”后，按 Rust 分期替换。

## 3. 迁移红线（触发 Rust）

| 指标 | 目标红线 |
|---|---|
| `search` / `map` 平均耗时（典型仓库） | > 3s 且连续 3 次回归 |
| 单次任务失败率（自动化场景） | > 2% |
| CLI 冷启动时间（无缓存） | > 500ms 且无法通过优化解决 |
| 发布安装复杂度 | `pip/uv` 之外的分发问题持续出现 |

满足红线后，按 Rust 分期替换执行：先补齐 `map/search/diff` 对齐与稳定性，再推进 Rust 分发能力；命令面与 MCP 契约保持不变。

## 4. 路线图（分阶段）

### M1：契约固定（0~1 周）
- 交付：
  - 统一 `codeatlas/semble` JSON 输出 schema（含 `map/search/diff/init/mcp`）；
  - 错误码与退出码规范；
  - `stdout` / `stderr` 分离规范；
  - `--json` 输出字段稳定（不主动破坏兼容）。
- 验收：
  - 新的 schema 文档可被 `tests` 覆盖；
  - `map/search/diff` 在命令缺参/参数错误下返回可追踪错误码。

### M2：性能与稳定性（1~3 周）
- 交付：
  - map/search/diff 的并行路径（I/O 与文件扫描）；
  - 结果可复用与基准日志；
  - `make` / `just` 上的 smoke 与 release 仍完全通过；
- 验收：
  - `make smoke` 与 `just smoke` 在典型仓库内时长可观测、波动可控；
  - 缓存回退路径覆盖到位（无 map 时自动退化）。

### M3：多语言准备（3~6 周）
- 交付：
  - CLI 契约端点定义（gRPC/stdio/MCP 共用字段）；
  - 单一二进制封装方案调研（Rust 优先）与核心库可替换点定义；
  - 决策文档：何时全量迁移、何时保持 Python + 外层包装。
- 验收：
  - 给出可执行迁移矩阵与风险清单；
  - 具备回滚策略与双栈对账脚本（新旧实现结果比对）。

### M4：应用化交付（6~8 周）
- 交付：
  - agent-facing app runtime 的执行路径定义（命令/缓存/并发行为）；
  - 与 `docs/roadmap/agent-cli-platform-agent-app-roadmap.md` 的统一执行对齐。
- 验收：
  - `make smoke` + `make perf` 在本阶段形成可持续周报；
  - 完成 `agent-cli-platform-agent-app-runtime` 子任务并对外发布。

## 5. 输入/输出

- 输入：
  - 本主 ROADMAP 的季度目标；
  - 当前测试与 smoke 报告；
  - 开源贡献反馈（安装、启动、错误排障）。
- 输出：
  - 本路线图下每阶段子任务的执行 PR；
  - `codeatlas` / `semble` 对 agent 的行为一致性报告；
  - 每季度版本更新附带本路线图进度摘要。

## 6. 立即行动（本周）

- 在 PR/开发流程里新增一个“CLI 契约校验子任务”；
- 输出统一示例：
  - `codeatlas search --json`
  - `codeatlas map --json`
  - `codeatlas diff --json`
- 冻结文案：将“先契约后重构”作为里程碑入口，并在主 roadmap 中做链接。

## 7. 执行记录模板（任务认领后直接填）

> 用法：每次任务认领后，复制「待开始」行替换实际信息；状态变更后补时间戳与证据。

### 统一字段

- `task_id`：任务唯一标识（如 `CA-2026-001`）
- `owner`：认领人
- `scope`：对应子任务文件（如 `Q3-2026-Foundation` 或 `subtasks/...md`）
- `checkpoint`：当前里程碑（如 `M1`）
- `status`：`todo | in_progress | blocked | done | skipped`
- `start_time`：`YYYY-MM-DD HH:MM:SS`
- `done_time`：`YYYY-MM-DD HH:MM:SS`
- `evidence`：命令输出、PR 链接、构建日志路径
- `notes`：阻塞项/风险/下一步

### 执行记录（可直接追加）

| task_id | checkpoint | scope | owner | start_time | done_time | status | evidence | notes |
|---|---|---|---|---|---|---|---|---|
| CA-2026-000 | M0 | docs/roadmap/agent-cli-platform-roadmap.md | - | 2026-05-28 09:00:00 | - | todo | - | 任务认领后直接替换行 |

### 任务状态更新样例（可复制）

```text
task_id: CA-2026-xxx
checkpoint: M1
scope: docs/roadmap/subtasks/agent-execution.md
owner: YourName
status: in_progress
start_time: 2026-05-28 09:15:00
done_time: -
evidence: -
notes: 已完成子任务拆解，等待 PR review
```

```text
task_id: CA-2026-xxx
checkpoint: M1
scope: docs/roadmap/subtasks/agent-execution.md
owner: YourName
status: done
start_time: 2026-05-28 09:15:00
done_time: 2026-05-28 10:42:00
evidence: make smoke, tests/test_map_diff_smoke.py, PR #xx
notes: 完成验收，等待下一任务接续
```

### 每周快照（周报时用）

- 周期：每周五 17:00
- 更新逻辑：
  - 标记 `in_progress / blocked / done / skipped` 对应任务；
  - 对于 `blocked` 任务补 `notes` 中的阻塞项与预计恢复时间；
  - 对 `done` 任务补 `evidence` 与 `done_time`；
  - 必须保留至少一条 `done` 记录与一条 `blocked`（如有）记录以便回看。
