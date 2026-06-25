# Subtask: map-search-quality

Owner: Core Engineer
Last update: 2026-05-28

## 目标
把 map/search 的“有用性、稳定性、可解释性”提升为可以量化检查的质量标准。

## 任务
- 统一 map 缓存命中/回退路径日志提示（有 map / 无 map）
- 明确 search 与 find-related 的输出格式兼容性
- 补充建议输出时的 `content` 区分（code/docs/config/all）
- 将 `diff` 建议与变更文件挂钩后的结果写入冒烟验证模板

## 验收指标
- map 存在时 `search` 输出具备稳定字段（`file`, `line`, `score`, `content_type`）
- map 缺失时 search 仍可运行并明确提示 fallback
- `make smoke` 在每次运行后会有 map 与 search 的可复用输出

## 依赖关系
- 依赖基础 CLI 命令可用性（来自 `ops-bootstrapping`）
- 与 `release-automation` 协作，形成回归快照清单
