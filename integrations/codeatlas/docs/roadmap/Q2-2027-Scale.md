# Q2 2027 Scale

Owner: Product Lead
Last update: 2026-05-28
关键目标：形成可传播、可认领、可复用的任务与发布闭环。

## 目标
形成可传播的开源增长闭环：每个方向都能快速产出可执行任务，形成贡献者认领机制。

## 里程碑
- [ ] 发布模板化子任务池（行业/框架）并在 ROADMAP 中可追踪认领
- [ ] 提供一键升级与清理指引（`uv tool upgrade` / 缓存清理）
- [ ] 形成跨社区文档分发模板（`docs`、`AGENTS`、`CLAUDE.md`）

## 参考子任务
- [release-automation](./subtasks/release-automation.md)
- [agent-experience](./subtasks/agent-experience.md)
- [map-search-quality](./subtasks/map-search-quality.md)

## 交付物
- 第三方可复用的 subtask 清单样式
- 标准化升级脚本与回滚建议
- 公开贡献者入口（任务认领注记 + 验收截图/日志要求）

## Definition of Done
- 至少发布 1 份面向热门框架（例如 Python / TS）的一键模板文件
- `make release DRY_RUN=true` / `just release DRY_RUN=true` 在不联网场景给出清晰的可恢复提示
- 每次 release 版本更新附带 `docs/ROADMAP.md` 对应季度说明

## 风险与依赖
- 模板化内容可能过度复杂，需要持续精简
- 无法统一的外部社区文档要求导致交付口径漂移
