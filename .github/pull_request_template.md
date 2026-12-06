## Summary

<!-- 变更内容与目的；涉及 OpenSpec 变更时注明变更名 -->

#### Test plan

<!-- 勾选已完成的验证项，删除不适用项 -->
- [ ] `uv sync` 严格对齐后本地测试通过（防脏环境假绿）
- [ ] `ruff check` / `ruff format --check` 通过
- [ ] 新增/变更的依赖已全部 `uv add` 声明（未手动 pip 安装）
- [ ] 文档已同步：受影响的功能文档（docs/tasks/、docs/modules/）、指南（docs/guides/）已更新
- [ ] 涉及配置 schema/机制变更时：AGENTS.md 与 [配置 UI 设计约定](../docs/guides/config-ui-design.md) 已同步
- [ ] 涉及实机行为的变更：实机验证项已列出并标注授权前提
