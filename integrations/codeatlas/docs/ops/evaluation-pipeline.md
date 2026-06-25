# CodeAtlas 评测 Pipeline（完整链路）

## 目标

把实验标准化成一个可复用、可审计的流程：

- 统一一次采样的查询集合（`scripts/ablation_queries.json`）
- 跑多轮 `codeatlas`/`rg+read`/SOTA baseline（可用则跑，不可用则标记）
- 计算统一指标：  
  - 时间（`elapsed_ms`，含任务级、baseline 级、迭代级）
  - Token 估算（命中片段与上下文读取开销）
  - 准确度（`precision@k`、`recall@k`）
  - 对齐率（`top_k_overlap`，codeatlas 与对比 baseline 的命中重叠）
- 输出可直接用于汇报的 `JSON + Markdown + CSV`

## 一键执行

```bash
make benchmark
```

等价于：

```bash
python3 scripts/eval_pipeline.py \
  --ablation-root ~/hzh/item_bo/repohub/ablation \
  --query-plan scripts/ablation_queries.json \
  --repo mcp-code-graph \
  --repo CodeGraphContext \
  --iterations 2 \
  --top-k 3 \
  --output-dir .codeatlas/reports \
  --output-prefix benchmark \
  --run-perf \
  --perf-timeout 120
```

`just benchmark` 作为同名入口也可直接使用。

## 产物说明

- `.codeatlas/reports/benchmark-<run_id>.json`  
  标准化 JSON，包含所有指标聚合、迭代元数据、环境指纹和基线状态。
- `.codeatlas/reports/benchmark-<run_id>.md`  
  面向汇报的 Markdown，适合直接贴到评测说明。
- `.codeatlas/reports/benchmark-<run_id>-rows.csv`  
  任务行级明细，用于后续画图或交叉核查。

如果开启 `--run-perf`，还会额外生成：

- `.codeatlas/reports/benchmark-<run_id>-perf.json`  
  map/search 性能侧基线（来自 `scripts/perf_baseline.py`）。

## 报告字段速查

- `summary.iterations_ok / iterations`
  - 说明多轮可复现性是否稳定。
- `summary.by_baseline`
  - 每个 baseline 的成功率、耗时分位、token 分位、`precision@k`/`recall@k`、重叠率。
- `summary.pairwise_advantage`
  - 与 `rg_read` 的时延与 token 优势对比。
- `environment`
  - 运行环境（python、平台、关键外部依赖可用性、git commit）。

## 推荐实验口径（对外宣发）

1. **固定迭代**：同一 `--run-id` 下复跑 2~3 次，输出 `rows_csv` 比较方差。
2. **固定查询口径**：优先使用 `scripts/ablation_queries.json`，并按仓库/任务类型分开汇报。
3. **指标解释**：  
   - Token 降低不是“少读无效信息”，还要看 `recall@k` 没有明显回撤。  
   - 速度提升与对齐率同时上升时，才可用于“可替代性”主张。
4. **失败归因**：如 baseline 标记 `unavailable`，应在报告注脚说明缺失原因（例如 MCP/环境依赖）。

## 权威发布闸门（可用于 POC/复盘）

为避免“可视化漂亮但可疑”的情况，新增闸门要求：

- `payload.status == "ok"`
- `payload.summary.iterations_ok == payload.summary.iterations`
- `summary.by_baseline[*].unavailable` 为 0 时可跳过；>0 时必须有 `unavailable_reasons` 明确原因
- `summary.pairwise_advantage` 中 `baseline == pairwise_baseline` 的 `count >= pairwise_min_samples`

执行示例（建议用于发布前）： 

```bash
make benchmark-gate GATE_MIN_PAIRWISE_SAMPLES=20
```

该目标会在内部把闸门失败作为非零退出码返回，并在 `*.md` 和 `*.json` 里附带：

- `summary.release_gate.enabled`
- `summary.release_gate.passed`
- `summary.release_gate.pairwise_baseline`
- `summary.release_gate.pairwise_min_samples`
- `summary.release_gate.checks[*]`

## 常见命令

- 快速 smoke（单仓库）：

```bash
python3 scripts/eval_pipeline.py \
  --ablation-root ~/hzh/item_bo/repohub/ablation \
  --query-plan scripts/ablation_queries.json \
  --repo mcp-code-graph \
  --iterations 1 \
  --top-k 3 \
  --output-dir .codeatlas/reports \
  --output-prefix ci-badge
```

- 完整 + perf：

```bash
python3 scripts/eval_pipeline.py \
  --ablation-root ~/hzh/item_bo/repohub/ablation \
  --query-plan scripts/ablation_queries.json \
  --repo mcp-code-graph \
  --repo CodeGraphContext \
  --iterations 2 \
  --top-k 5 \
  --run-perf \
  --perf-top-k 5 \
  --perf-timeout 120 \
  --output-dir .codeatlas/reports \
  --output-prefix benchmark
```

## 权威报告输出规范（对外展示版）

我们把“能拿去讲给评审/业务看”的标准放到同一份 JSON + Markdown 里：

- `summary_json`：标准化原始数据（可复现性、审计）
- `markdown`：对外展示可读版
- `rows_csv`：任务行级明细（方便独立复算和绘图）
- `perf_json`（可选）：`--run-perf` 采到的热/冷启动对照

### 口径固定项

- 时间：`elapsed_ms`（以 CLI 任务级耗时为主）
- Token：`estimated_tokens`（`tiktoken cl100k_base`，失败回退到词数近似）
- 准确度：`precision@k`、`recall@k`、`first_relevant_rank`
- 对齐率：`top_k_overlap`（与 codeatlas 的 top-k 重叠率）
- 可复现性：`iterations` / `iterations_ok`
- 环境指纹：python 版本、平台、git commit、工具可用性（uv/rg/npx/mcp sdk）

### 一次可展示报告应包含的判断

1. 报告中明确标注哪些 baseline 是 `ok`、`error`、`unavailable`
2. `pairwise_advantage` 只比较 `codeatlas vs baseline_ref（默认 rg_read）`
3. 至少给出 2 轮迭代（建议 3 轮）和任务集重复率（`reproducible` 指标）
4. 任何明显偏大/偏小的异常点都列在 `rows_csv` 并给出重放脚本

### 自动化建议

- CI 建议固定：
  - `make benchmark`（或等价 `make benchmark` + `make validate-contract`）
  - 对 `summary_json` 做 JSON schema 校验并将 `status != ok` 或 `iterations_ok < iterations` 设为质量闸门。
- 产出文档建议在 PR 描述中附上：
  - `summary_json` 文件名（含 run_id）
  - 数据版本（query plan hash）
  - 对应 `git commit` 与运行脚本命令
