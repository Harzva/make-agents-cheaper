# Q3 2026 Foundation

Owner: Project Maintainer
Last update: 2026-05-28

## 目标
把“可运行的开发流程”变成默认状态：新仓库能按固定命令完成初始化、健康检查、最小冒烟。

## 里程碑
- [ ] 完成任务面板与执行链路文档化
- [ ] 实现 `make setup / make doctor / make smoke` 与等价 `just` 任务
- [ ] 定义 `subtasks/` 目录规范与引用规则

## 参考子任务
- [ops-bootstrapping](./subtasks/ops-bootstrapping.md)
- [release-automation](./subtasks/release-automation.md)

## 交付物
- 新增 `docs/ROADMAP.md`
- 新增 `docs/roadmap/` 下 3-4 个季度文件
- 新增 `docs/roadmap/subtasks/` 目录与基础任务模板
- 新增 `Makefile` 与 `justfile`，命令集合等价

## Definition of Done
- 只要 `make setup && make smoke` 可以通过，团队成员就能在干净环境完成首次初始化
- `make setup` 可重复执行，且不依赖手工环境修复
- 在本季度内，至少一条 PR 必须提交并更新一个季度文档

## 风险与依赖
- 依赖成员本地 PATH 中包含 pip 安装器或 `.venv/bin`（计划中已提供 fallback）
- 依赖 `uv` 可选；无 uv 时 `make setup` 回落到 `pip install -e .`
