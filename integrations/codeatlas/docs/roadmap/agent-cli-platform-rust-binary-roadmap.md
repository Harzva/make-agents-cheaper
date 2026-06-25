# Agent CLI Platform Rust Binary Roadmap (v3)

Last update: 2026-05-28

## 目标

把 `CodeAtlas` 的高频核心能力直接落成 Rust 二进制主路径，形成面向 Agent 的低延迟、低波动、可回退的执行模型：

- 第一阶段：`map/search/diff` 和缓存路径先上 Rust，先提体验；
- 第二阶段：`codeatlas` 命令自动走二进制（Python 仅保留回退与兼容）；
- 第三阶段：在可观测的对账和门禁下把 Rust 提升为默认入口。

## 架构决策：Python / Rust / Go

### 先行模型（建议）

- Python（平台层）
  - 命令文案、帮助信息、错误解释；
  - MCP/AGENTS 子任务文案与执行说明；
  - Python 作为 fallback 和兼容桥接（永远保留）。
- Rust（数据平面）
  - `map/search/diff/init` 的核心执行；
  - 缓存索引、符号抽取、文本扫描、过滤；
  - `--json` 性能路径与路径建议输出。
- Go（候选）
  - 只在 Rust 明确不满足场景时启动 PoC：如企业环境对 Rust 交付链路有持续约束、或供应链合规要求迫切；
  - 目前不在本计划主路径启动 Go 重写。

### 何时切 Go

- 连续 2 次版本对账失败，且 14 天内无工程上有效修复；
- Rust 在关键环境（至少 2 个生产级系统）存在稳定性硬瓶颈；
- Go 的运维/发布总成本可量化低于 Rust 现有链路。

满足这些条件才会启动 Go 作为替代分支，否则继续聚焦 Rust 二进制主线。

## 长期路线（24 个月）

| 阶段 | 时间 | 核心目标 | 交付 | 关键验收 |
|---|---|---|---|---|
| M0 - Foundation | 0-2 个月 | 合约冻结、回退通道清晰 | `rust-platform-contract-freeze`, `validate-contract`、回退文案 | 契约字段稳定；fallback 一条命令可直接执行 |
| M1 - Parity | 3-6 个月 | 建立稳定双栈对账 | `make dual-smoke`, `make perf`, map/search/diff 与 Python 对齐 | `top_k_match_rate >= 0.75`，2 个真实仓库对账 |
| M2 - Distribution | 7-10 个月 | 二进制可复制分发 | release 资产、sha256、更新说明、安装路径 | `make release-rust --dry-run`、`make release --dry-run` 均通过 |
| M3 - Agent Default | 11-14 个月 | Agent 场景默认走 Rust | `init/find-related/diff` Rust 优先，Python 仅 fallback | 主链路成功率提升，平均定位时间可观测下降 |
| M4 - Governance | 15-18 个月 | 版本治理与开源运营 | 月度门禁报告、回归模板、社区认领机制 | 每次 release 附 perf+契约报告 |
| M5 - Scale | 19-24 个月 | 生态化扩展 | 行业模板、插件/IDE 集成路径、跨平台巡检 | 社区可独立接任务并按周记录闭环 |

## 直接可执行的四层工作流

### 1) 契约层（必须先做）

- 固定命令与 JSON envelope：
  - `map/search/diff/init/find-related/mcp`
  - `status/command/schema_version/elapsed_ms/data`
- 统一失败模型（错误码 + 错误阶段）
- 每次字段变更必须先补 tests 再上线

### 2) 数据平面层（Rust 主力）

- `map/search/diff` 优先 Rust 执行；
- `--content code/docs/config/all` 一致处理；
- `.codeatlas/cache/map.json` 统一 schema（含 `schema_version`、`repo_fingerprint`）；
- 冷/热路径指标：`cache_hit_rate`、`elapsed_ms`、`result_count`。

### 3) 路由与降级层

- `codeatlas` 默认尝试 Rust；
- 失败时 fallback 到 Python，并打印：
  - runtime（rust/python）
  - error code
  - 可复现命令
  - 2 个恢复动作（清缓存、重装、回退）

### 4) 分发与发布层

- 支持入口：
  - `uvx --from "codeatlas[mcp]" codeatlas`
  - `cargo install --git` 或发布 binary
  - 本地安装（`make setup`）
- 发布流程加上签名校验与安装回退说明

## 任务模板（按周执行）

### Sprint A（第 1-2 周）
- Rust 数据层补齐命令边界，输出行为冻结
- 把 `codeatlas` 的运行时探测逻辑收敛为单点
- 输出：`rust` 与 `python` 同时能解析同一组 smoke 样例

### Sprint B（第 3-6 周）
- 完成 `diff` 的 JSON 契约及输出字段完整性
- `make dual-smoke` 和 `make rust-smoke` 进入自动化脚本
- 输出：每次 CI 触发的门禁记录

### Sprint C（第 7-10 周）
- 交付分发与升级闭环
- 完善安装文档（3 条安装路径）
- 输出：可执行 `make release-rust DRY_RUN=true`

### Sprint D（第 11-14 周）
- Agent 场景模板打通（init + map + search + diff）
- 更新 `.claude/agents` 指令模板
- 输出：agent 命令成功率看板

### Sprint E（第 15 周起）
- 性能门禁进入发布前置
- 失败演练（cache 损坏、命令失联、权限异常）纳入周演练
- 输出：故障恢复时间与修复建议标准化

## 具体里程碑（按季度）

### Q3 2026（Foundation）

- Owner: Project Maintainer + Core Engineer  
- 交付：
  - 契约冻结完成
  - `validate-contract`、`rust-smoke` 可复用
- 验收：
  - `map/search/diff` 命令可复现执行

### Q4 2026（Parity）

- Owner: Core Engineer + QA  
- 交付：
  - `dual-smoke` + `perf` 常态化
  - 对账报告接入 release 前置检查
- 验收：
  - 性能门禁通过（P95 不退化）

### Q1 2027（Distribution）

- Owner: Product Lead + Release Engineer  
- 交付：
  - Rust 二进制安装路径与校验链路
  - release 级文档更新
- 验收：
  - 首次新环境可在 5 分钟内看到 `codeatlas-rs` 可用

### Q2 2027（Agent）

- Owner: Docs & DX + Core Engineer  
- 交付：
  - `codeatlas init --agent` 与 Rust 路径联动
  - 失败 fallback 演练完成
- 验收：
  - 典型 agent 场景无额外人工参数干预可落地

### Q3-Q4 2027（Scale）

- Owner: Product Lead  
- 交付：
  - 任务模板标准化
  - 周报 + 发布看板持续更新
- 验收：
  - 任务可按文件认领，不依赖口头传递

## 关键指标（每周追踪）

- 可见收益：`map` 重建时长、`search` 冷启动 P95、`diff` 输出准备时长；
- 稳定性：`fallback` 率、`fallback` 平均恢复时长；
- 一致性：`contract` 字段完整率、失败场景建议是否命中；
- 体验：新手从 clone 到 `make smoke` 时间。

## 风险与回滚

- 风险 1：Rust 与 Python 行为仍有边界差异  
  - 对策：契约优先，边界差异记录在 changelog + 对应 fallback；
- 风险 2：发布链路复杂导致安装失败  
  - 对策：多入口 + hash 校验 + 失败重试文档；
- 风险 3：团队并发开发导致重复实现  
  - 对策：每一阶段只扩一个责任面，优先补完 DoD 后再扩展。

## 关联子任务

- [rust-bootstrap](./subtasks/rust-bootstrap.md)
- [rust-platform-contract-freeze](./subtasks/rust-platform-contract-freeze.md)
- [rust-native-foundation-phase1](./subtasks/rust-native-foundation-phase1.md)
- [rust-performance-gate](./subtasks/rust-performance-gate.md)
- [rust-distribution-ga](./subtasks/rust-distribution-ga.md)
- [agent-cli-platform-agent-app-runtime](./subtasks/agent-cli-platform-agent-app-runtime.md)
- [agent-cli-platform-contract](./subtasks/agent-cli-platform-contract.md)

## 执行记录模板（可复制）

```text
task_id: CA-RS-YYYY-###
checkpoint: M0|M1|M2|M3|M4|M5
scope: docs/roadmap/subtasks/<id>.md
owner: <name>
owner_role: <role>
start_time: YYYY-MM-DD HH:MM:SS
done_time: -
status: todo
evidence: -
notes: -
```

### 当前追踪（示例）

| task_id | checkpoint | scope | owner | start_time | done_time | status | evidence | notes |
|---|---|---|---|---|---|---|---|---|
| CA-RS-101 | M0 | subtasks/rust-platform-contract-freeze.md | - | - | - | todo | - | 先冻结 JSON 契约 |
| CA-RS-102 | M1 | subtasks/rust-native-foundation-phase1.md | - | - | - | todo | - | 补齐 diff 契约 |
| CA-RS-103 | M1 | subtasks/rust-performance-gate.md | - | - | - | todo | - | dual/perf 对账 |
| CA-RS-104 | M2 | subtasks/rust-distribution-ga.md | - | - | - | todo | - | release 资产与校验 |
| CA-RS-105 | M3 | subtasks/agent-cli-platform-agent-app-runtime.md | - | - | - | todo | - | Agent 场景集成 |
