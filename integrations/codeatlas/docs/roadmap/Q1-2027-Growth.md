# Q1 2027 Growth

Owner: Docs & DX
Last update: 2026-05-28

## 目标
把工具体验做成“3 分钟上手、5 分钟排障”，让小白可独立完成首次检索与差异分析。

## 里程碑
- [ ] 完善新手快速启动指南
- [ ] 提供可复用样例仓库模板命令序列
- [ ] 增加 `codeatlas` / `semble`/`uvx` 的上手入口说明

## 参考子任务
- [agent-experience](./subtasks/agent-experience.md)
- [ops-bootstrapping](./subtasks/ops-bootstrapping.md)

## 交付物
- 新手命令卡（search / find-related / map / diff）
- 失败场景手册（路径不存在、无依赖、索引为空）
- 代码仓库中 `.claude/agents` / `AGENTS.md` 引导的标准示例

## Definition of Done
- 从 `git clone` 到 `make smoke` 平均时长 ≤ 10 分钟（基于团队样本）
- 新手文档在文档中可被单独检索到（`README` 或 `CONTRIBUTING` 显著入口）
- 用户报错建议命令至少覆盖 5 个常见场景

## 风险与依赖
- 命令行环境差异（Linux/macOS/WSL）会影响新手引导准确率
- `UV`、`git` 不同版本对错误提示格式不一致
