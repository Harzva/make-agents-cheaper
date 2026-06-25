# Subtask: release-automation

Owner: Core Engineer
Last update: 2026-05-28

## 目标
把发布行为标准化，降低“版本发布时的偶发失败”。

## 任务
- 定义 `make release DRY_RUN=true` 的前置校验清单
- 校验 `pyproject.toml` 与版本号一致性
- 校验 `CHANGELOG.md` 更新存在（至少含最新版本）
- 生成/检查 Python 构建产物（`python -m build`）
- 在 release 前自动跑 validate-contract + smoke + perf 作为硬性门禁

## 验收指标
- 任意 release 提交必须先通过 `make release DRY_RUN=true` 或 `just release DRY_RUN=true`
  （包含 `validate-contract`、`smoke`、`perf`）
- 构建失败、版本缺失、变更记录缺失时返回非零并给出原因
- 升级命令（`uv tool upgrade`）有明确可执行建议

## 依赖关系
- 依赖 `ops-bootstrapping` 的 `doctor` 与 `smoke` 结果可用性
- 依赖 `CONTRIBUTING.md` 明确 release 入口
