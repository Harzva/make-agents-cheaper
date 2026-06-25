# Subtask: agent-cli-platform-performance-baseline

Owner: Core Engineer  
Last update: 2026-05-28

## 目标

建立 map/search 基线记录机制，支持性能退化可复现、可量化判定。

## 任务

- 实现 `scripts/perf_baseline.py`（内部按命令顺序执行：
  `map --json`、`search ... --json`）；
- 输出 JSON 与 Markdown 摘要，包含：
  - map 耗时（ms）
  - search 耗时（ms）
  - cache 命中状态与差异命中率
  - 结果文件数、symbol 数、diff 改动文件数
- 将基线任务挂到 `make smoke`（非阻断）或新增 `make perf`（建议）
- CI/本地只保留“告警阈值快照”不阻断（初期）；
- 当 `--json` 输出缺字段时写入告警事件。

## 验收

- 运行基线脚本可在 `5` 分钟内完成（常规测试仓库）
- 输出可直接被脚本或人类读取（含版本号、时间戳、schema）
- 可在 2 次执行后看到“热缓存明显快于首次构建”趋势
- 产生的日志文件路径稳定可追溯

## 依赖关系

- 依赖：`agent-cli-platform-contract`
- 依赖：`release-automation`
