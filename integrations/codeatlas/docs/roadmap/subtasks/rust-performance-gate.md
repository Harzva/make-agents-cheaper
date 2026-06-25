# Subtask: rust-performance-gate

Owner: QA / Core Engineer  
Last update: 2026-05-28

## 目标

给 Rust 二进制建立明确、可执行的性能与行为门禁，确保从 Python 切换到 Rust 时是“可量化、可回退、可持续”的。

## 关键门禁

### 性能门禁（初始版本）

- `map` 冷启动（`--json`）延迟与 Python 版本对比应可稳定衡量；
- `search` P95（典型仓库）相比当前 Python `baseline` 不应退化；
- `map` 二次运行（命中缓存）应明显快于冷启动；
- 二进制启动时长要比 Python 方案有显著改善（或在相同量级）。

### 行为门禁

- 结果集 `result_count`、`path`、`start_line`、`score` 等关键字段可解析；
- `--content all/docs/config/code` 过滤行为一致；
- `diff` 或回滚场景时失败退出码可定位、日志包含建议动作。

## 门禁工作方式

1. 建立 `rust-baseline` 与 `python-baseline` 的对照模板；
2. 每次进入 R2 阶段要求执行对照，并产出指标；
3. 在 `make smoke` 中添加可选 `--rust`/`--binary` 参数路径（默认不阻断）；
4. 在 `make release DRY_RUN=true` 中校验最近 2 次指标报告存在且字段完整；
5. 如门禁失败，禁止将 Rust 二进制标记为默认主执行路径，回退到 Python。

## 验收标准

- 至少 2 个真实仓库场景通过门禁；
- 性能指标报告每次包含：
  - `schema_version`
  - `repository`
  - `repo_fingerprint`
  - `map.elapsed_ms`
  - `search.elapsed_ms`
  - `cache.hit_rate`
  - `parity.top_k_match_rate`
- 门禁失效必须有明示修复建议（例如：重建缓存、增量扫描、回退到 Python）。

## 依赖

- `rust-bootstrap`
- `agent-cli-platform-performance-baseline`
- 当前 `make/perf` 采集链路

