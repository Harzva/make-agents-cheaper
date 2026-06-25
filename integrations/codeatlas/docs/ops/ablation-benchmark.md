# Ablation Benchmark 指南（用于验证 CodeAtlas 是否更快、更省 token）

## 目标

把实验对象限定为三类能力：

- `codeatlas map`（构建/更新索引）
- `codeatlas search`（检索）
- `codeatlas diff`（变更建议，可选）

对比对象：

- `rg + read`（传统 grep+阅读）
- `codeatlas search`（map-aware 命中）

关键指标：

- `time`：`map` 耗时、`search` 耗时（p50 / p95 / 平均）
- `token`：命中片段/读取文件的 token 估算（优先 `tiktoken`，缺失则回退到分词近似）
- `accuracy`：在给定 `ground truth` 文件集上做 `precision@k`、`recall@k`

## Semble 的实验方法（已确认）

`MinishLab/semble` 在 README 明确给出他们的评估口径：

- 使用 `benchmarks/annotations` 中的人工任务作为查询集（约 1251 条，覆盖语义/架构/符号）。
- baseline 主要是 `rg + read`（将 query 切关键词、`rg` 定位，再按匹配文件读入）。
- `grep+read` 与 `semble` 同步做 token 计数（使用 `cl100k_base`）。
- `token efficiency` 指标定义为“首次命中相关文件前的 token 消耗”并报告 `expected tokens` 与多个 token budget 下的 recall。
- `speed` 用 `index time`（冷启动）和 `query p50`（热路径）分别统计。

结论中“~98% fewer tokens”对应的是：与 `ripgrep + read` 相比，
`semble` 在首次命中相关文件时平均 token 只要约 `566`，而 `ripgrep + read` 是约 `45,692`。

## 可执行脚本

我们已经加了一个最小可运行脚本：

```bash
python scripts/ablation_benchmark.py \
  --ablation-root ~/hzh/item_bo/repohub/ablation \
  --query-plan scripts/ablation_queries.json \
  --repo mcp-code-graph \
  --repo CodeGraphContext \
  --top-k 3 \
  --out .codeatlas/reports/ablation.json \
  --md .codeatlas/reports/ablation.md
```

说明：

- `--query-plan` 是可选，没传时脚本会用默认兜底查询；
- 每个 query 可以带 `expected_patterns`（`fnmatch` 风格）作为 ground truth；
- `rg + read` 是 baseline（传统方法）；
- 输出 JSON 会落到 `.codeatlas/reports/ablation.json`，如需 markdown 同时加 `--md`。

如果要跑完整实验 pipeline（含重复次数、指标聚合、基线对齐率、Markdown 汇总与可复用 CSV），请用：

```bash
make benchmark
# 或
python scripts/eval_pipeline.py \
  --ablation-root ~/hzh/item_bo/repohub/ablation \
  --query-plan scripts/ablation_queries.json \
  --repo mcp-code-graph \
  --repo CodeGraphContext \
  --iterations 2 \
  --top-k 5 \
  --output-dir .codeatlas/reports \
  --output-prefix benchmark \
  --run-perf
```

## 关于两个 SOTA 对比仓库的速度问题

- `JudiniLabs/mcp-code-graph` 和 `CodeGraphContext` 的 README/文档没有给出可复用的完整 benchmark 数值（如冷启动索引时间、p50 的统一实验数字）。
- 它们更像“能力说明 + 集成方式”说明，不直接提供固定吞吐曲线。
- 在同一实验框架里比较时建议先跑：
  1) `codeatlas` 方案（已可量化）  
  2) `rg + read`（可本机复现）  
  3) 若要比较第三方 MCP 的“远端可视化/图查询能力”，必须先写 adapter（调用其命令/接口并统一定义命中结果/成本统计），否则不具备可比指标。

## 建议执行顺序（实验 SOP）

1. 先建立统一查询池（至少 30～100 个 query，覆盖 `code/docs/config`）。
2. 先跑一次 `codeatlas map`（`--rebuild`），再跑多次 `search` 采暖机 p95。
3. 再跑 `rg + read` baseline。
4. 对有 `expected_patterns` 的 query 计算 `precision@k / recall@k`，做趋势图。
5. 保存每次执行的 report；关注中位数、95分位与 token 指标是否持续下降。
