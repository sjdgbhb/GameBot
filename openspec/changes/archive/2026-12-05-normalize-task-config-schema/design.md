# Design

## Context

当前任务配置由 TOML 多层继承合并而成，runner 通过 `get_task_view(cfg, task_name)` 读取最终视图，配置 UI 通过用户补丁库写回覆盖路径。路线引用由配置系统在合并后解析注入，用户补丁路径迁移已有版本化机制：`config/data/path_migrations.json` + `config/store/path_migrations.py`。

本变更只规范跨任务共享概念与删除死配置；任务特有参数仍保持领域内聚。动机与范围见 `proposal.md`，外部契约见 `specs/task-config-schema/spec.md`。

并行约束：

- 仓库已有配置继承、路线管理、原子任务规则等未归档变更，实施时不得回滚这些工作区修改。
- 未来 `add-block-orchestration` 会引入更通用编排；本次只迁移现有三种编排形态，不预先实现 block 编排。
- 本变更不新增窗口输入/截图流程，因此不涉及 `bind_window` 上下文边界或 `force_refresh_layered` 时机；也不改变主环境与 dm_bridge 子进程边界。

## Goals / Non-Goals

**Goals:**

- 为循环控制、接近参数、编排配置、路线引用、元数据与顶层覆盖建立单一 canonical 形状。
- runner 只消费新路径；旧路径在加载/校验阶段失败，不做双读兼容。
- 用户补丁库在版本升级时自动迁移可映射路径；不可映射路径保留为失效补丁。
- 配置 UI、schema 生成、lint、任务模板与文档写回/展示同一路径。
- 迁移后的配置仍保持扁平、可读，不为形式一致引入深层包装。

**Non-Goals:**

- 不统一任务特有业务参数（如钓鱼抛竿区域、巡逻区域、无尽难度、声望阈值）的名称或结构。
- 不统一循环计数语义为同一种业务含义；`count` 的单位由任务文档说明（提交次数、钓竿次数、局数或轮数）。
- 不引入通用 schema 框架（如 pydantic/jsonschema）或完整类型系统；只实现本项目需要的轻量校验。
- 不改变路线点 actions 的执行语义，不调整战斗/施法运行逻辑。
- 不实现未来 block 编排，也不做真实游戏窗口实机验证。

## Decisions

### 1. 采用浅层分组，而不是全平铺或全类型化深嵌套

canonical 根结构为：

```toml
[this]
name = "..."
description = "..."
route = "..."             # 仅单一路线任务

[this.loop]
count = 50                # 主循环目标次数/局数/轮数；0 表示不限（仅允许无限循环的任务）
interval = 0.1            # 主循环间隔秒数

[this.approach]
walk_mode = 2
walk_time = 1

[this.orchestration]
# 仅编排任务使用；形状见决策 4
```

理由：

- 全平铺会继续产生 `npc_walk_mode` 这类以场景命名的共享概念，且无法表达“这是一组循环控制”。
- 完全按实体类型深嵌套（如 `task.execution.loop.primary.count`）会增加记忆和补丁路径成本，违背“简洁、清晰、易用”。
- 三个浅层共享组足够覆盖当前不一致点，也给未来共享概念留下明确归属。

备选方案：保留平铺字段但统一命名；拒绝，因为循环/接近/编排在 UI 和补丁路径中仍缺少清晰边界。

### 2. `loop.count` 统一命名次数概念，但不强行统一业务单位

映射原则：

- `task_times`（个人成就成功提交次数）→ `loop.count`
- `max_times`（钓鱼抛竿次数、圣骑士风龙轮次上限）→ `loop.count`
- `games`（无尽/刷局数局数）→ `loop.count`
- `patrol.rounds`（巡逻轮数）→ `loop.count`
- `loop_interval_time` / `fishing_interval_time` → `loop.interval`

`count` 只是结构名；每个任务的 description/文档必须说明它表示提交次数、抛竿次数、局数还是轮数。`interval` 均为秒。

备选方案：分别使用 `target`、`limit`、`rounds` 等语义化字段；拒绝，因为这会把同一“主循环次数”概念继续分裂成多个名字，配置 UI 也无法形成稳定控件。

### 3. `approach` 只表达“接近执行锚点”，不限定为 NPC

`npc_walk_mode` / `npc_walk_time` 改为：

```toml
[this.approach]
walk_mode = 2
walk_time = 1
```

`walk_time` 保留原叶子名，因为它表示接近后的等待时间；放在 `approach` 下后不再带 `npc_` 前缀。风龙裂隙等非 NPC 锚点也使用同一结构。

多原子编排中对单个原子任务的接近等待覆盖仍使用叶子名 `walk_time`（位于 `orchestration.atomic_tasks` 条目内），避免引入第二种同义命名。

### 4. `orchestration` 容纳现有三种编排，但不预先抽象通用 block

三种现有形态：

```toml
# 多原子编排
[[this.orchestration.atomic_tasks]]
key = "venomous_snake"
walk_time = 2

[[this.orchestration.route_segments]]
route = "northeast_ruins"
tasks = ["venomous_snake"]
```

```toml
# 固定子任务编排：每日声望
[this.orchestration.blackstone]
enabled = true
progress_label = "黑石城"
target_reputation = 150
reputation_per_run = 5

[this.orchestration.blackstone.loop]
interval = 1.5
```

```toml
# 节日活动中的可选子流程
[this.orchestration.reputation]
enabled = false

[this.orchestration.fishing]
enabled = true
```

子任务自身若有循环间隔，也在该子任务作用域内使用 `loop.interval`，保证“间隔字段永远叫 `loop.interval`”这一规则机械可检查；但子表的其他业务参数不强行包装。

备选方案：把 `blackstone` / `forest` 也统一成 `atomic_tasks`；拒绝。它们是固定流程而非可组合原子任务，强行统一会丢失领域语义并增加无谓转换层。

### 5. 删除 `combat_mode` 与空 `hero_skills`，路线点 actions 是唯一施法来源

`combat_mode` 当前没有 runner 消费方；配置 UI 暴露它会制造“可调”的假象。路线节点 `actions` 已能配置技能、物品和消息，因此：

- runner 不新增 `combat_mode` 读取；
- 配置 UI 删除对应控件；
- schema/lint 将 `combat_mode` 与 `hero_skills` 视为旧字段；
- 用户补丁指向这些路径时迁移为 orphaned。

### 6. 校验放在配置系统核心，lint 做更具体的文件级诊断

实施时新增轻量任务 schema 校验模块（建议 `config/system/task_schema.py`），在合并任务树后、runner 使用前执行：

- 扫描 `war3.jiubing2.tasks` 下的任务节点；
- 拒绝保留字段旧名：`task_times`、`max_times`、`games`、`patrol.rounds`、`loop_interval_time`、`fishing_interval_time`、`npc_walk_mode`、`npc_walk_time`、顶层 `atomic_tasks`/`route_segments`/`blackstone`/`forest`、`enable_blackstone`/`enable_forest`/`enable_reputation`/`enable_fishing`、`combat_mode`、`hero_skills`；
- 校验 `loop.count`、`loop.interval`、`approach.walk_mode`、`approach.walk_time` 类型；
- 校验基础任务有效视图含非空 `name`/`description`；
- 校验 `[kk]` 只允许完整 KK 平台任务声明。

`config lint` 复用同一规则，并额外读取原始 TOML 以报告文件名/行级附近位置；核心加载错误至少报告完整配置路径。这样避免“lint 通过但 runner 读到旧字段”或“runner 报错但 lint 不知情”。

备选方案：只做 lint，不在加载期失败；拒绝，因为用户可绕过 lint 直接运行，硬切换会失去保障。

### 7. 迁移表需要支持任务变体通配

现有 `path_migrations.py` 只做精确前缀匹配。旧字段可能出现在变体任务路径中，例如：

```text
war3.jiubing2.tasks.achievements.personal_玩家A.task_times
```

只登记基任务路径无法迁移这类补丁。因此实施时扩展迁移条目格式，允许路径段中使用 `*` 通配一个任务名段，例如：

```json
"war3.jiubing2.tasks.achievements.personal*.task_times": "war3.jiubing2.tasks.achievements.personal*.loop.count"
```

规则：

- `*` 只匹配同一路径段内部字符，不跨 `.`；
- 前缀语义保留：命中旧路径或其子路径时保留后缀；
- 新路径中的 `*` 按旧路径对应匹配结果回填；
- 目标冲突仍标记 orphaned，绝不覆盖用户补丁；
- 无通配的旧条目保持现有行为。

备选方案：枚举当前仓库所有变体路径；拒绝，因为用户本地可能已有未入库变体，且该方案对未来一次性迁移不可靠。

### 8. 迁移映射表

以下路径均相对任务节点省略公共前缀 `war3.jiubing2.tasks.<group>.<task>`；实施时在 `path_migrations.json` 中写完整路径，并为有变体的任务使用决策 7 的通配。

| 任务/范围 | 旧路径 | 新路径 | 备注 |
|---|---|---|---|
| personal | `task_times` | `loop.count` | 成功提交次数 |
| personal | `loop_interval_time` | `loop.interval` |  |
| endless/endless | `games` | `loop.count` | 局数 |
| endless/endless_single | `loop_interval_time` | `loop.interval` | 供 endless 继承/读取 |
| fishing | `max_times` | `loop.count` | 抛竿次数 |
| fishing | `fishing_interval_time` | `loop.interval` |  |
| game_count | `games` | `loop.count` | 局数 |
| game_count | `loop_interval_time` | `loop.interval` |  |
| patrol_loot | `patrol.rounds` | `loop.count` | `patrol` 其余特有字段保留 |
| paladin_wind_dragon | `max_times` | `loop.count` | 轮次上限 |
| upgrade_stigmata | `loop_interval_time` | `loop.interval` |  |
| 原子任务（5 个） | `npc_walk_mode` | `approach.walk_mode` | 黑石 swift、毒蛇、蛇蛋、小炎蛇、风龙 |
| 原子任务（5 个） | `npc_walk_time` | `approach.walk_time` | 同上 |
| paladin_wind_dragon | `npc_walk_mode` | `approach.walk_mode` | 接近裂隙锚点 |
| paladin_wind_dragon | `npc_walk_time` | `approach.walk_time` |  |
| personal | `atomic_tasks` | `orchestration.atomic_tasks` | 数组子路径整体迁移 |
| personal | `route_segments` | `orchestration.route_segments` | 数组子路径整体迁移 |
| daily_reputation | `enable_blackstone` | `orchestration.blackstone.enabled` |  |
| daily_reputation | `enable_forest` | `orchestration.forest.enabled` |  |
| daily_reputation | `blackstone` | `orchestration.blackstone` | 整表迁移，保留业务字段 |
| daily_reputation | `forest` | `orchestration.forest` | 整表迁移，保留业务字段 |
| daily_reputation | `blackstone.loop_interval_time` | `orchestration.blackstone.loop.interval` | 需优先于整表或按最长前缀匹配 |
| daily_reputation | `forest.loop_interval_time` | `orchestration.forest.loop.interval` | 同上 |
| ingame_special | `enable_reputation` | `orchestration.reputation.enabled` |  |
| ingame_special | `enable_fishing` | `orchestration.fishing.enabled` |  |
| blackstone/swift/upgrade_stigmata | `combat_mode` | `null` | 标记失效 |
| snake/venomous_snake 等空占位 | `hero_skills` | `null` | 标记失效 |

迁移条目按“最长旧路径优先”应用，避免 `blackstone` 整表改写抢先吞掉 `blackstone.loop_interval_time` 的特殊目标。若实现时证明通用前缀迁移无法处理“整表迁移中的例外字段”，则改为不整表迁移 `blackstone`/`forest`，逐项列出业务字段映射；不得静默丢失子键。

版本号建议随下一个破坏性发布使用 `0.2.0`。已有 `0.1.3` 迁移条目不受影响，版本差量机制会连续应用。

### 9. UI 不引入新旧路径映射层

配置 UI 可继续手工布局，但每个控件直接绑定 canonical 路径：

- 循环次数控件写 `...loop.count`；
- 循环间隔控件写 `...loop.interval`；
- NPC 接近控件写 `...approach.*`；
- 启停控件写 `...orchestration.<child>.enabled`。

删除 stigmata 表单中的 `combat_mode` 控件。 schema 生成与 `config new` 模板也只生成新字段。

备选方案：UI 保留旧数据模型并在保存时转换；拒绝，因为这会把兼容层长期留在用户输入路径上，违背硬切换目标。

## Risks / Trade-offs

- [用户补丁指向变体任务，普通前缀迁移漏迁] → 扩展受控通配符，并为通配回填、冲突、删除路径补测试。
- [`blackstone` 整表迁移与 `loop_interval_time` 特殊迁移顺序冲突] → 最长旧路径优先；无法安全表达时逐项枚举子字段。
- [`count` 结构统一但业务单位不同，用户可能误解] → description、UI 标签和任务文档明确单位；不假装语义完全一致。
- [校验过于严格误伤任务特有同名参数] → 旧字段名单只列保留词；`blackstone`/`forest` 作为编排保留词，未来任务若有同名领域概念需使用更具体命名。
- [并行未归档变更同时改配置系统/路线模型，实施冲突] → apply 前先 rebase/盘点当前工作区，按文件分批修改并运行现有配置测试；不回滚无关修改。
- [硬切换导致旧配置直接无法启动] → 错误消息给出新路径；迁移表自动处理用户补丁；仓库 TOML 在同一变更内全部迁移。

## Migration Plan

1. 先迁移仓库出厂 TOML 到新 schema，并同步 runner 读取点。
2. 增加核心 schema 校验与 lint 诊断，确保任何遗漏的旧字段在测试中失败。
3. 更新配置 UI、schema 生成、`config new` 模板与文档。
4. 扩展 path migration 通配能力，添加 `0.2.0` 迁移条目。
5. 升级包版本到包含该迁移表的发布版本；启动时自动应用 `(旧版本, 新版本]` 的迁移。
6. 回滚策略：代码层面无运行时开关；如需回滚，恢复上一发布包。用户补丁库因迁移只改写路径且冲突/删除均保留记录，不静默删除，可人工恢复或重新补丁。

## Open Questions

无。`count` 的业务单位不统一是有意决策，不影响 spec、设计或任务拆分。
