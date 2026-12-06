# Spec Delta

## Purpose

任务配置 schema 为任务 TOML、runner、配置 UI、用户补丁路径与文档提供统一契约。它规范跨任务共享概念的命名与放置方式，同时保留任务特有参数的领域内聚组织，避免为了形式一致而制造深层或冗余结构。

## ADDED Requirements

### Requirement: 任务元数据

系统 SHALL 要求每个基础任务在 `[this]` 中定义非空 `name` 与 `description`。`name` 是日志、浮窗与配置 UI 的显示名；`description` 是任务用途与流程的简短说明。任务变体可继承基任务元数据，不得因为变体未重复声明而报错。

#### Scenario: 基础任务缺少描述

- **WHEN** 校验一个基础任务 TOML，且 `[this]` 缺少 `description` 或值为空字符串
- **THEN** 配置校验失败，并指出该任务缺少必填 `description`

#### Scenario: 变体继承元数据

- **WHEN** 变体任务只声明 `target_player` 等差异字段并 extends 基任务
- **THEN** 配置校验通过，任务视图继承基任务的 `name` 与 `description`

### Requirement: 统一循环控制

系统 SHALL 用 `[this.loop]` 表达所有任务的主循环控制：`count` 表示主循环目标次数/局数/轮数，`interval` 表示两次主循环之间的间隔秒数。`count` 必须是非负整数，`interval` 必须是非负数值；允许无限循环的任务 SHALL 以 `count = 0` 表示不限，要求有限次数的任务 SHALL 校验 `count >= 1`。任务配置不得使用 `task_times`、`max_times`、`games`、`patrol.rounds`、`loop_interval_time` 或 `fishing_interval_time` 表达同一概念。

#### Scenario: 读取统一循环配置

- **WHEN** 任务配置包含 `[this.loop] count = 50`、`interval = 0.1`
- **THEN** runner 以 50 次主循环目标和 0.1 秒循环间隔运行，不读取任何旧字段名

#### Scenario: 旧循环字段被拒绝

- **WHEN** 任务 TOML 使用 `task_times`、`max_times`、`games`、`patrol.rounds`、`loop_interval_time` 或 `fishing_interval_time`
- **THEN** 配置校验失败，并提示改用 `[this.loop]` 的对应字段

#### Scenario: 无限循环

- **WHEN** 支持无限循环的任务配置 `[this.loop] count = 0`
- **THEN** runner 将主循环解释为不限次数，直到任务特有停止条件或用户停止

### Requirement: 统一接近参数

系统 SHALL 用 `[this.approach]` 表达“走到任务起点/NPC/锚点附近”的接近参数：`walk_mode` 表示走法，`walk_time` 表示接近等待秒数。`walk_mode` 必须落在游戏支持的取值集合内，`walk_time` 必须是非负数值。任务配置不得使用平铺的 `npc_walk_mode` 或 `npc_walk_time`。

#### Scenario: NPC 接近参数

- **WHEN** 原子任务配置 `[this.approach] walk_mode = 2`、`walk_time = 1`
- **THEN** 接取与补提交时按 walk_mode 2 接近任务 NPC，并等待 1 秒

#### Scenario: 非 NPC 锚点也使用同一结构

- **WHEN** 风龙任务需要接近裂隙锚点而非 NPC
- **THEN** 仍使用 `[this.approach]`，不出现 `npc_walk_*` 命名

### Requirement: 路线引用边界

系统 SHALL 保持 `route` 作为单一路线任务的扁平引用字段：任务的执行由一条执行路线驱动时必须写 `route = "<路线id>"`；不使用执行路线的任务不得写 `route`；多原子编排任务不得把 extends 链上的原子任务路线合并成自身单一路线。任务节点不得以内联 `points` 替代路线实体引用。

#### Scenario: 单一路线任务

- **WHEN** 刷装备任务声明 `route = "patrol_strange_land_right"`
- **THEN** 配置系统解析该路线引用并把路线点注入任务视图供 runner 使用

#### Scenario: 多原子编排不暴露单一路线

- **WHEN** 多原子编排任务自身未声明 `route`，但 extends 的原子任务各自声明了 `route`
- **THEN** 编排任务视图不包含单一 `route`/`points`，执行路线只由编排配置组合

### Requirement: 统一编排容器

系统 SHALL 将任务编排配置放入 `[this.orchestration]`。多原子编排 SHALL 使用 `[[this.orchestration.atomic_tasks]]` 声明原子任务列表，并使用 `[[this.orchestration.route_segments]]` 声明路线片段、执行顺序和任务映射。固定子任务编排 SHALL 使用 `orchestration` 下的命名子表（如 `blackstone`、`forest`），每个子表用 `enabled` 控制是否执行。不得在 `[this]` 顶层使用 `atomic_tasks`、`route_segments`、`blackstone`、`forest` 或并行的 `enable_*` 开关表达同一编排概念。

#### Scenario: 多原子编排配置

- **WHEN** 个人成就任务在 `[[this.orchestration.atomic_tasks]]` 声明毒蛇、蛇蛋、小炎蛇，并在 `[[this.orchestration.route_segments]]` 声明路线映射
- **THEN** 配置系统按编排容器校验任务 key、路线引用与覆盖完整性，runner 按该容器执行编排

#### Scenario: 固定子任务启停

- **WHEN** 每日声望配置 `[this.orchestration.blackstone] enabled = false`、`[this.orchestration.forest] enabled = true`
- **THEN** runner 跳过黑石城子任务并执行森之城子任务

#### Scenario: 顶层编排字段被拒绝

- **WHEN** 任务 TOML 在 `[this]` 顶层使用 `atomic_tasks`、`route_segments`、`blackstone` 或 `forest` 表达编排
- **THEN** 配置校验失败，并提示迁移到 `[this.orchestration]`

### Requirement: 施法配置唯一来源

系统 SHALL 以路线点 `actions` 作为任务路线中施放技能、使用物品和发送消息的唯一配置来源。任务配置不得包含 `combat_mode` 或空 `hero_skills` 占位；配置 UI 不得展示或写入这些字段。

#### Scenario: 路线点施法

- **WHEN** 执行路线点包含 `type = "skill"` 的 action
- **THEN** runner 按路线点动作施放技能，不需要也不读取 `combat_mode`

#### Scenario: 旧战斗模式字段被拒绝

- **WHEN** 任务 TOML 包含 `combat_mode` 或 `hero_skills`
- **THEN** 配置校验失败，并提示施法应迁移到路线点 `actions`

### Requirement: 顶层覆盖边界

系统 SHALL 将 `[hero]`、`[war3]`、`[kk]` 与绝对寻址段视为跨命名空间覆盖，而不是任务自身 schema 的必填部分。`[hero]` 只用于任务固有英雄、物品栏或装备要求；`[kk]` 只允许实际使用完整 KK 平台能力的任务声明；`[war3]`/`[kk]` 绑定模式只在任务有明确前后台运行要求或必须纠正继承值时书写；绝对寻址补丁只允许作用于 extends 闭包内节点。任务不得为了形式整齐机械补齐这些段。

#### Scenario: 物品栏要求

- **WHEN** 钓鱼任务必须携带鱼竿
- **THEN** 该任务可用 `[hero] inventory` 声明鱼竿，这不视为 schema 不一致

#### Scenario: 无英雄任务不补齐 hero 段

- **WHEN** 刷局数任务不依赖英雄或物品栏
- **THEN** 该任务不写 `[hero]` 仍应通过配置校验

#### Scenario: KK 边界

- **WHEN** 不操作 KK 平台的局内任务声明 `[kk]`
- **THEN** 配置校验失败或发出阻断性错误，提示只有完整 KK 平台任务才能声明该段

### Requirement: 配置硬切换与用户补丁迁移

系统 SHALL 在 runner 中只消费新 schema 字段，不为旧字段提供双读回退。版本升级时，系统 SHALL 通过版本化路径迁移表改写用户库中可映射的旧补丁路径；无法映射或对应字段已删除的补丁 SHALL 标记为失效（orphaned）并保留记录，不得静默删除或静默继续生效。

#### Scenario: 补丁路径迁移

- **WHEN** 用户库存在指向 `war3.jiubing2.tasks.endless.endless.games` 的补丁，且版本升级到包含 schema 迁移的版本
- **THEN** 该补丁路径改写为 `war3.jiubing2.tasks.endless.endless.loop.count`

#### Scenario: 删除字段补丁保留为失效

- **WHEN** 用户库存在指向某任务 `combat_mode` 的补丁
- **THEN** 迁移后该补丁被标记为失效并展示给用户，记录不被删除，也不会被 runner 消费

### Requirement: 配置 UI 与 schema 一致

系统 SHALL 让配置 UI、schema 生成与任务模板只暴露、读取和写入新 schema 路径。UI 可继续按任务类型做手工布局，但字段标签背后的补丁路径必须与统一 schema 一致；不得出现 UI 显示新名称而写回旧路径的映射层。

#### Scenario: UI 保存循环次数

- **WHEN** 用户在配置 UI 修改多局无尽局数并保存
- **THEN** 写入用户补丁的路径是 `...loop.count`，不是 `...games`

#### Scenario: 新任务模板

- **WHEN** 通过配置 CLI 创建新任务模板
- **THEN** 模板包含必填 `name`/`description` 与规范示例，不包含旧循环字段、`npc_walk_*`、`combat_mode` 或空 `hero_skills`
