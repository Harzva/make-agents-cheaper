# Agent CLI Platform 下一阶段执行路线（vNext）

Last update: 2026-05-28

> 目标：在不换语言前提下，先把面向 agent 的可消费行为打到生产级，再以同一份契约驱动语言栈决策。

## 背景

- 当前阶段已完成：`map/search/diff` 基础链路、`make/just` 命令体系、初版契约验证。
- 下一步重点：**稳定接口、可观测与可选重写策略**。
- 任何语言重构必须先满足契约 + 门禁通过，再评估替换收益。  
- 本阶段更推荐使用 [agent-cli-platform-agent-app-roadmap.md](./agent-cli-platform-agent-app-roadmap.md) 统一执行。

## 里程碑（2～6 周）

### M1：契约闭环（第 1 周）
- 交付
  - 产出 `docs/contracts/cli_json_schema_v1.md`（JSON 字段名、字段类型、必选/可选、示例 payload）
  - 为 `map/search/diff` 的 `--json` 输出增加 `command`、`status`、`elapsed_ms`、`schema_version` 统一字段
  - 在 `tests/test_cli_contract.py` 中补齐错误码与字段类型检查
- 验收
  - `python -m pytest -q tests/test_cli_contract.py` 无失败
  - 同步 `make validate-contract` 通道

### M2：release 门禁对齐（第 2 周）
- 交付
  - `make release` 在执行前强制通过 `make validate-contract`（DRY-RUN 与非 DRY-RUN 均一致）
  - `release` 输出新增 `baseline` 与 `contract` 门禁状态
  - 将 `docs/CONTRIBUTING`/`README` 的发布入口指向该链路
- 验收
  - `make release DRY_RUN=true` 与 `make release` 都会在契约失败时中断
  - 产物清单（dist）可复现且可追溯

### M3：性能基线（第 2～4 周）
- 交付
  - 新增 `scripts/perf_baseline.py`（仅一次性工具脚本），记录同一仓库 `map/search` 的:
    - 首次 build 时间
    - 热缓存回访时间
    - top-k 默认场景耗时分位点
  - 以 `docs/ops/perf-baseline.md` 保存基线说明与阈值
- 验收
  - 在 `make smoke` 后可直接跑基线脚本，输出 JSON/Markdown 双格式日志
  - 形成“回归红线”（如 P95 > 3s）用于决策门

### M4：agent-facing App 形态决策（第 4 周）
- 交付
  - 增加《Python / Go / Rust》技术栈决策文档（保留 Python 可运行态）
  - 明确并行策略：Python 作为 CLI/契约编排层，底层重计算可平行化/后置迁移
  - 形成“触发重写条件”与“切换回退策略”
- 验收
  - 发布一个可执行的迁移决策说明（Owner可拍板是否开启 PoC）

## 并行开发建议

- 平台组：负责 `contract + release` 路径固定化（Owner: Core Engineer）
- 性能组：负责基线脚本、阈值和 CI 报警（Owner: QA / Infra）
- 工程组：负责文档和脚本可复用封装、agent 模式体验（Owner: Docs & DX）

## 子任务映射

- [agent-cli-platform-contract](./subtasks/agent-cli-platform-contract.md)
- [agent-cli-platform-performance-baseline](./subtasks/agent-cli-platform-performance-baseline.md)
- [agent-cli-platform-language-option](./subtasks/agent-cli-platform-language-option.md)
- [agent-cli-platform-agent-app-runtime](./subtasks/agent-cli-platform-agent-app-runtime.md)
- [release-automation](./subtasks/release-automation.md)

## 输入与输出

- 输入：
  - 本主路线图与季度目标
  - `make/just` 的冒烟与发布结果
  - 用户反馈（安装/启动/排障）
- 输出：
  - 每周更新的任务状态（含执行命令、通过截图/日志）
  - 可见的 `agent-facing` 契约版本号（v1）
  - 下一步是否启动 Go/Rust PoC 的决策结论

## 一页式验收标准

- 所有任务关联 `map -> search -> diff` 闭环场景可复用且无新增破坏
- `make setup && make smoke && make release DRY_RUN=true` 形成“最小生产就绪”门禁
- `codeatlas` 与 `semble` 的行为口径保持一致（别名和参数兼容）
