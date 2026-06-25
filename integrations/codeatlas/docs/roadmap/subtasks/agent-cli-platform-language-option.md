# Subtask: agent-cli-platform-language-option

Owner: Product Lead  
Last update: 2026-05-28

## 目标

明确 agent-facing CLI 在长期里的语言栈策略：Python 留存多少核心、何时引入 Go/Rust。

## 决策框架

### 继续 Python 的条件
- 已满足 `map/search/diff` 可用性和契约稳定；
- 搜索延迟未触发红线（参见平台计划 M1）；
- 主要瓶颈来自外部检索/IO，而非语言运行时；
- 团队更重视交付速度与生态工具兼容（MCP/AGENTS）。

### 触发 Go/Rust 候选的条件
- `search/map` 在 3 次连续回归中 `P95` 超过 3s；
- 每周发布前人工排障时间显著上升；
- CLI 启动与并发扩展成为核心瓶颈（而非模型算法）。

### 实施要求（若触发）
- 仅从 `core` 协议和 JSON 契约层重写，保留当前 Python 命令层兼容桥；
- 先做 1~2 周 PoC，再评估功能完整性与回归风险；
- 保留 Python fallback，确保 1 周内可回退。

## 任务

- 编写 Go/Rust PoC 边界文档：启动流程、参数映射、错误模型；
- 评估“最小可替代组件”范围（I/O 并行与索引构建）；
- 形成回归对比清单：同一 query 的 top-k、同一 diff 的文件识别一致性；
- 输出《语言重构决策记录》并附风险与 rollback 方案。

## 验收

- 文档可直接作为 Q2 决策输入，不影响当前生产分支；
- 决策文档定义下一步 90 天内技术动作（是否启动 PoC、是否停止）。

## 依赖关系

- 依赖：`agent-cli-platform-performance-baseline`
- 依赖：`agent-cli-platform-contract`
