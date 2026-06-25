# Subtask: agent-experience

Owner: Docs & DX
Last update: 2026-05-28

## 目标
确保新手/小白能快速上手，减少配置猜测成本。

## 任务
- 统一 `AGENTS`/`CLAUDE` 示例调用语句
- 增加 `codeatlas init --agent <name>` 的默认工作流说明
- 补充 uvx 不装包的替代命令（`uvx --from "codeatlas[mcp]" codeatlas ...`）
- 整理 1 页「常见报错 + 一键修复建议」

## 验收指标
- 新手在 `CONTRIBUTING.md` 或项目 `README` 找到统一入口
- `codeatlas` 与 `semble` 命令的行为一致说明可见
- `make smoke` 前后新增/更新 AGENTS 模板均可回归验证

## 依赖关系
- 依赖基础文档入口（`ops-bootstrapping`）
- 依赖 release 规范（`release-automation`）保持文档变更可追踪
