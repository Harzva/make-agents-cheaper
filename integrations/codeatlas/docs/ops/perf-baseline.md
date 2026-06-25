# 性能基线（Stage-1）

## 命令

```bash
make perf
```

说明：
- baseline 工具会先清空（可选）并重建 map，再并行跑一组 `search` query，形成冷热对比。

输出文件：

- `.codeatlas/perf/baseline-*.json`（可用于机器人/CI 二次解析）
- `.codeatlas/perf/baseline-*.md`（给人类看）

## 字段说明（JSON）

`scripts/perf_baseline.py` 输出包含：

- `data.map.cold.hot`：`map` 冷/热构建耗时与文件数
- `data.search.cold/hot`：每个 query 的耗时、命中数、p50
- `data.delta`：冷热差分（正值表示热路径更慢）

## 示例判定阈值（建议）

- `search` 热缓存 p50 通常应不高于冷缓存 p50；
- `search_p50_delta_ms` 长期为正且大于 `50ms` 说明有回归趋势；
- 新增基线脚本失败会直接让命令失败（便于排查），发布前请先确认环境/权限。

## 与发布链路关系

- `make release` 会在 smoke 后执行 `make perf`，产线结果可作为 release 记录。  
- `make validate-contract` 用于确保输出 schema 不回退，未通过将直接阻断 release。
