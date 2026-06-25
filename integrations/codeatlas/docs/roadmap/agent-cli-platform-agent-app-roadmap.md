# Agent-Facing App 运行时路线（vNext）

Last update: 2026-05-28

## 目标

把 `codeatlas` 的 agent-facing 体验从“单一 CLI 命令”升级为“可扩展应用平台”：
- 在不破坏当前 Python 使用方式的前提下，先把并发与可观测能力打满；
- 为后续 Go/Rust 原生加速留出清晰、可回退的迁移边界；
- 把关键命令（`map/search/diff`）的体验统一为 agent 可消费的应用动作，而非一次性脚本。

## 结论（先验决策）

### 第一阶段策略：Python 主导，先并行后替换
- **先实现**：Python 侧的并行扫描与索引构建（线程池 / 进程池分工）；
- **同步输出**：JSON 契约不变，CLI 行为不变；
- **待触发条件满足再重构**：连续三次回归中 `search`/`map` P95 连续超出红线（见 `agent-cli-platform-language-option.md`），再评估 Go/Rust PoC；
- **回退约束**：任何并行优化不改变 `map/search/diff` API 字段与退出码语义。

### 长期方向：保留 Python 接口层，逐步外移计算核心
- Python 负责参数解析、缓存策略、agent 协议桥接、错误模型；
- Go/Rust 仅承载可测量瓶颈（例如大仓库文件索引、符号扫描并发核心）；
- 保留双栈对账：`top-k`、`diff` 回归建议集合与 Python 结果一致率 >= 95% 视为可替换门槛。

## 下一步里程碑（2～4 周）

### M1：可观测最小应用化（第 1 周）
- 交付：
  - 新建 `docs/roadmap/subtasks/agent-cli-platform-agent-app-runtime.md`；
  - 明确 `app` 运行时动作定义：`map/search/diff/init` 的输入、输出、失败码、超时；
  - 新增 `make`/`just` 的验证入口命令文档（若失败给出建议修复动作）。
- 验收：
  - 文档可直接驱动任务认领；
  - 执行路径能从 `docs/ROADMAP.md` 一跳到对应 subtasks。

### M2：Python 并行路径（第 1～3 周）
- 交付：
  - 对 `map` 增加并行文件采集（I/O 并发读取）；
- 验收：
  - `make perf` 在典型仓库中可看见“冷/热路径延迟”。

### M3：Go/Rust 决策桩（第 3～4 周）
- 交付：
  - 产出迁移决策记录（是否启动 PoC）；
  - 输出 `Python keep / Go PoC / Rust PoC` 的收益对比模板（含预计收益、实现代价、回退方案）；
- 验收：
  - 由项目 Owner 在一次会议内拍板；
  - 明确 30 天内是否进入 PoC、PoC 成果指标、是否继续 Python 迭代。

## 对 `python vs Go/Rust` 的执行建议

- 先并行 + 缓存再测，不要一上来就语言迁移；
- 如果红线触发：优先做 Go 的 `map` 子进程服务 PoC，再视情况接入 Rust 的高并发符号扫描；
- 任一语言路线必须满足：  
  1) 与 Python CLI 行为兼容（参数、JSON envelope）；  
  2) 24h 内可回退到纯 Python；  
  3) 2 周内产出可比对报告。

## 里程碑交付与验收

- `make smoke` 与 `make perf` 作为 M2 结束条件；
- 对于 language-option 的决策输出，要求在 `docs/roadmap/agent-cli-platform-next-phase.md` 中补充“采纳结论 + 下一季度计划”；
- `make release DRY_RUN=true` 不得因为并发改造而新增错误；
- 新增 `map -> search -> diff` 的并行回归场景可复用。

## 子任务映射

- [agent-cli-platform-agent-app-runtime](./subtasks/agent-cli-platform-agent-app-runtime.md)
- [agent-cli-platform-language-option](./subtasks/agent-cli-platform-language-option.md)
- [agent-cli-platform-performance-baseline](./subtasks/agent-cli-platform-performance-baseline.md)

## 依赖关系

- 依赖：`agent-cli-platform-contract`
- 依赖：`release-automation`

