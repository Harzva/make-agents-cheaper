# Subtask: agent-cli-platform-agent-app-runtime

Owner: Core Engineer  
Last update: 2026-05-28

## 目标

把下一阶段 agent-facing 应用行为落成可执行工作项，明确 Python 并行增强和 Go/Rust 决策边界。

## 任务

- 设计并发布“应用动作”定义（`map/search/diff`）：包含输入输出、失败码、超时、重试与缓存策略；
- 在现有 CLI 中对关键执行环节增加并发能力（不改变现有 JSON 约定）；
- 将并发优化结果写入 `perf` 报告指标，形成回归趋势；
- 补充一条“可回退路线”到文档：遇到重构失败时如何恢复纯 Python 主线；
- 输出 Go/Rust PoC 决策模板（范围、对比指标、回退条件）。

## 执行命令

- `make perf`
- `make smoke`
- `make validate-contract`
- `make release DRY_RUN=true`

## 验收指标

- `codeatlas map/search/diff` 的并行优化不改变行为兼容性；
- `make smoke` 连续两次通过且可见性能基线日志；
- `make validate-contract` 仍稳定通过；
- 形成一份明确定义的语言迁移建议（是否启动 PoC、何时启动、退出条件）。

## 依赖关系

- 依赖：`agent-cli-platform-contract`
- 依赖：`agent-cli-platform-performance-baseline`

