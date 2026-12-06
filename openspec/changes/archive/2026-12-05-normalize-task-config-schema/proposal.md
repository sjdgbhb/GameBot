# Proposal

## Why

任务 TOML 的共享概念当前有多种写法：循环次数同时存在 `task_times` / `max_times` / `games` / `patrol.rounds`，NPC/锚点接近参数平铺为 `npc_walk_*`，编排参数分散在 `atomic_tasks` / `route_segments` / `blackstone` / `forest` 等临时结构中。schema  drift 已经影响 runner、配置 UI、用户补丁路径与文档的一致性；`combat_mode`、空 `hero_skills` 还存在“配置了但无人消费”的误导。

## What Changes

- 建立统一任务配置 schema：**只规范共享概念与编排容器，不把所有任务强行改成同一个形状**；任务特有参数仍按领域内聚放置，原则是简洁、清晰、易用。
- **BREAKING**：循环控制统一为 `[this.loop]`：`count` 表示主循环目标次数/局数/轮数，`interval` 表示主循环间隔；迁移 `task_times`、`max_times`、`games`、`patrol.rounds`、`loop_interval_time`、`fishing_interval_time`。
- **BREAKING**：起点/NPC/锚点接近参数统一为 `[this.approach]`：`walk_mode`、`walk_time`；迁移 `npc_walk_mode`、`npc_walk_time`。“approach” 不假设目标一定是 NPC（风龙裂隙也是锚点）。
- **BREAKING**：编排配置统一放入 `[this.orchestration]`：多原子编排使用其下的 `atomic_tasks` / `route_segments`；每日声望等固定子任务编排使用命名子表（如 `blackstone` / `forest`）并以 `enabled` 控制启停；局内特殊任务的流程开关同样归入编排容器。
- `route` 保持单一路线任务的扁平引用写法：有单一执行路线的任务必须写 `route`；无路线任务不写；多原子编排不得把继承来的原子任务路线误认为自身单一路线。
- **BREAKING**：删除 `combat_mode` 与空 `hero_skills` 占位；施法行为只由路线点 `actions` 表达，不再保留一个无人消费的“战斗模式”开关。
- `description` 成为所有基础任务的必填元数据（变体可继承），供配置 UI、文档与任务识别使用。
- 明确顶层覆盖边界：`[hero]` 只写任务固有英雄/物品栏要求；`[war3]` / `[kk]` 只写命名空间级运行要求（如绑定模式）且 `[kk]` 仅限实际使用 KK 平台的任务；绝对寻址补丁只允许给 extends 闭包内节点做编排调参。是否出现这些段由规则决定，不要求每个任务机械补齐。
- 配置 lint/schema 生成/runner/配置 UI/模板/文档同步切换到新字段；用户库补丁路径通过既有 `path_migrations.json` 硬切换迁移，删除字段对应补丁标记失效，不静默删除用户数据。

## Capabilities

### New Capabilities

- `task-config-schema`: 任务配置的统一 schema、共享字段命名、编排容器、路线引用边界、顶层覆盖边界、旧字段禁用与用户补丁路径迁移规则。

### Modified Capabilities

<!-- 无：现有已归档 specs（claim-registry/window-claim/config-ui-navigation）不覆盖任务配置 schema。 -->

## Impact

- **影响环境**：主环境 `.venv`（配置引擎、runner、配置 UI、lint、测试、文档）；不修改大漠桥接 `.venv-dm`。
- **输入注入/截图约束**：本变更只调整配置 schema 与消费入口，不改变大漠绑定、输入注入、WGC 截图或窗口认领实现，不触碰“双环境隔离”与“禁止 dx 截图”约束。
- **受影响代码/数据**：`src/GameBot/config/data/war3/jiubing2/tasks/**/*.toml`、`config/system`、`config/schema_gen.py`、`config/__main__.py`、`runner/tasks/war3/jiubing2/**`、`config_ui/**`、`tests/**`、任务与配置文档。
- **用户数据影响**：指向旧字段的 SQLite 补丁按版本化路径迁移改写；`combat_mode` 等被删除配置路径的补丁标记为失效（orphaned），由用户显式处理。
- **回滚思路**：工厂 TOML 与代码可通过 git 分支整体回退；用户库在迁移前沿用既有备份机制，且失效补丁只标记不删除。
