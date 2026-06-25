# Subtask: Rust Distribution & GA Readiness

Owner: Product Lead + Release Engineer  
Last update: 2026-05-28

## 目标

- 将 Rust 二进制打造成默认可执行分发路径，兼顾 open-source 与生产环境可复制性。
- 实现“一键安装、一键升级、自动回退”的最小闭环。

## 交付项

- 发布资产清单：
  - Linux/macOS 的二进制打包流程；
  - SHA256 与校验脚本；
  - 版本发布说明模板（含 Rust 与 Python 同步字段）。
- `Makefile/just` 里补齐：
  - `make rust-smoke`；
  - `make release-rust`（可选 dry-run）。
- 文档补齐：
  - 新手安装路径（克隆后 5 分钟内完成第一条搜索）；
- `CODEATLAS_BIN` 自动探测与 `uvx` 兼容提示。

## Definition of Done

- 新手场景可直接从 release 资产获取二进制并运行；
- `make release DRY_RUN=true` 与 `make release-rust DRY_RUN=true` 均可通过；
- 发生回退时，用户可按文档在 2 条命令内恢复到 Python 路径。

## 验收标准

- 有发布日志说明 `Rust 二进制版本` 与 `Python 兼容版本`；
- 至少两周发布窗口内无高优先级回归未处理；
- 社区友好程度提升可观测（安装问题咨询减少或可追踪）。 
