# Subtask: ops-bootstrapping

Owner: Project Maintainer
Last update: 2026-05-28

## 目标
建立一套最小可复用的本地运行流程，团队成员不再依赖“口头说明”。

## 任务
- 设计并验证 `setup` 命令的幂等性
- 完成 `doctor` 的环境与路径检查项
- 增加 `smoke` 的临时仓库生成、map/search/diff 闭环验证
- 在 `CONTRIBUTING.md` 中添加“make 与 just 的入口路径”

## 交付验证命令
- `make setup && make doctor && make smoke`
- `make release DRY_RUN=true`
- `just setup && just doctor && just smoke`
- `just release DRY_RUN=true`

## 验收指标
- 在干净环境运行 `make setup` 两次，返回码均为 0
- `make doctor` 输出包含 Python 版本、uv、git、CLI、缓存路径健康状态
- `make smoke` 执行时间可观测且失败时返回非零

## 工具入口
- `make setup`
- `make doctor`
- `make smoke`
- `just setup`
- `just doctor`
- `just smoke`
