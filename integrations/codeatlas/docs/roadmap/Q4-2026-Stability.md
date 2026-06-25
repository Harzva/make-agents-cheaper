# Q4 2026 Stability

Owner: Core Engineer
Last update: 2026-05-28

## 目标
提高发布和排障质量，让团队在问题出现前可重现并快速定位。

## 里程碑
- [ ] 为 `make release` 建立版本/变更日志/构建前置检查
- [ ] 打磨 `make doctor` 的可读诊断：路径、缓存、命令、依赖状态
- [ ] 完成 `map/search` 与 `diff` 的行为一致性回归清单

## 参考子任务
- [release-automation](./subtasks/release-automation.md)
- [map-search-quality](./subtasks/map-search-quality.md)

## 交付物
- `release` 门禁规则（版本号变化 + 发布日志 + 构建）
- 可复制的故障诊断输出（文本模板）
- `make doctor` 的告警等级（INFO/WARN/ERROR）可读输出

## Definition of Done
- CI 可固定执行：`make smoke && make release DRY_RUN=true` / `just smoke && just release DRY_RUN=true`
- 典型失败（缺少 `codeatlas`、`uv`/`git` 缺失、缓存不可写）给出建议修复命令
- 新增一个季度内未通过验收项即阻止发布

## 风险与依赖
- `Python`、`git`、`uv` 版本兼容性差异会引起诊断假阳性，需要持续调整
- 需要统一 release 命令执行前提（如构建依赖是否可联网下载）
