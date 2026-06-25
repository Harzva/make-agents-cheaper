# Subtask: agent-cli-platform-contract

Owner: Project Maintainer  
Last update: 2026-05-28

## 目标

先冻结 CLI 的 Agent-facing 契约，再决定后续是否重写执行层。

## 任务

- 统一 `codeatlas`/`semble` 的 `--json` 输出字段列表（map/search/diff）。
- 增加退出码与错误输出用例（参数错误、缺失文件、无缓存场景）。
- 将契约验证加入自动化执行链路。
- 在 `docs/ROADMAP.md` 中补充入口，不影响季度主线阅读密度。
- 将 `command/status/elapsed_ms/schema_version` 收敛为 map/search/diff 统一 envelope。
- 接入 `make release` 前置门禁：`make release` 必须先跑 `make validate-contract`。
- 并将 `make release` 门禁链完整化为：`make validate-contract -> make smoke -> make perf`。
- 新增性能基线任务（见 `scripts/perf_baseline.py`）。

## 执行命令

- `pytest -q tests/test_cli_contract.py`
- `make smoke`
- `make release DRY_RUN=true`
- `make perf`

## 验收指标

- `codeatlas map/search/diff --json` 可稳定解析为可预期 schema。
- 非 JSON 模式行为无回归（已有 `--json` 输出测试继续通过）。
- `make release DRY_RUN=true` 与 `make setup` 可用，说明文档入口可持续执行。
- 已发布 contract 文档：`docs/contracts/cli_json_schema_v1.md`。
- 发布链路使用 `make release -> validate-contract -> perf`（默认开启）。
