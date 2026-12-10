# world-model Specification

## Purpose

世界模型为九种兵器2 提供统一、可校验的位置与移动事实：锚点唯一持有坐标，移动事实支撑规划导航，作业轨迹只引用锚点，用户层事实与出厂事实有清晰隔离和冲突规则。

## Requirements

### Requirement: 锚点即位置

系统 SHALL 以锚点作为位置实体。场景坐标、小地图坐标与站立偏移 SHALL 只在锚点上定义一次；能力、作业轨迹、移动事实和任务配置 SHALL 通过锚点引用位置，SHALL NOT 复制锚点坐标。

#### Scenario: 多消费者共享锚点坐标

- **WHEN** 移动事实和作业轨迹都引用 `forest_city.fishing_spot`
- **THEN** 两者从该锚点读取同一份坐标定义，不各自保存坐标副本

#### Scenario: 拒绝重复坐标

- **WHEN** 配置尝试在引用锚点的同时为同一位置另存绝对坐标
- **THEN** 配置校验失败并提示坐标只能定义在锚点上

### Requirement: 移动事实统一建模

系统 SHALL 将场景内步行连接、传送连接、物品落点和层间会话边统一建模为移动事实。移动事实 SHALL 包含有向起止位置、代价或耗时、触发方式与必要前置；任何 A 到 B 的导航 SHALL 由这些事实参与规划，SHALL NOT 依赖作业轨迹。

#### Scenario: 步行连接参与导航

- **WHEN** 规划器需要从 `forest_city.menethil_waygate` 到 `forest_city.diana`
- **THEN** 可使用场景内步行连接事实获得该移动段及其耗时与走法

#### Scenario: 物品落点有条件参与导航

- **WHEN** 某物品声明了落点锚点但背包未持有该物品或冷却不可用
- **THEN** 对应物品移动事实不作为当前可执行移动方案

### Requirement: 步行移动事实双向声明

系统 SHALL 支持在场景内步行移动事实上声明 `bidirectional` 表示物理双向通行，加载时自动派生反向事实，而不是要求两个方向重复定义。反向事实的耗时与走法缺省与正向一致，SHALL 允许以 `reverse_time`/`reverse_walk_mode` 覆盖；方向相关的到达偏移 SHALL NOT 跨方向继承，反向到达偏移以 `reverse_to_offset` 单独声明。区域起点的接近走段与显式点序列路线 SHALL NOT 声明 `bidirectional`；同一对锚点的反向事实已显式定义时再声明 `bidirectional` SHALL 报错。

#### Scenario: 双向步行边自动派生反向

- **WHEN** 某步行连接声明 `bidirectional: true`
- **THEN** 导航可同时使用正向与反向事实，无需重复定义反向边

#### Scenario: 反向耗时不同可覆盖

- **WHEN** 某双向步行边的反向耗时与正向不同
- **THEN** 可用 `reverse_time` 表达该差异，正向 `time` 不受影响

#### Scenario: 重复定义反向边被拒绝

- **WHEN** 某步行连接声明 `bidirectional` 且其反向连接也被显式定义
- **THEN** 配置校验报错，要求二者只留其一

### Requirement: 同类物品共享冷却

系统 SHALL 将同类物品的共享冷却建模为世界事实。物品可声明 `cd_group`；同一 `cd_group` 内任一物品进入冷却时，同组其他物品 SHALL 视为同样处于冷却。未声明 `cd_group` 的物品 SHALL 按自身 key 独立判定冷却。

#### Scenario: 水晶共享冷却

- **WHEN** 黄色水晶与其他颜色水晶都声明 `cd_group: crystal`
- **THEN** 使用任意一种水晶后，规划器不得假定另一种水晶立即可用

#### Scenario: 传送卷轴共享冷却

- **WHEN** 多个不同目的地的传送卷轴声明同一 `cd_group`
- **THEN** 使用任意一种传送卷轴后，其他传送卷轴同样视为处于冷却

#### Scenario: 一次性血瓶/蓝瓶共享冷却

- **WHEN** 多个一次性消耗血瓶或蓝瓶分别声明同一共享冷却组
- **THEN** 同组物品共享冷却，血瓶组与蓝瓶组互不影响

### Requirement: 锚点技能面板统一建模

系统 SHALL 将 NPC 与交互实体的技能面板统一建模为锚点上的 `skills` 表。每个条目 SHALL 以语义键命名并声明 `action` 类型（如 quest/teleport/upgrade/shop/craft/boss/enter/reset/flip 等开放词汇）；固定格子 SHALL 写 `grid: [行, 列]`（1-based），列号运行时计算的分页格子 SHALL 用 `page`/`row` 表达。任务接取格的技能键 SHALL 与对应原子任务 key 同名。配置与运行层 SHALL NOT 在锚点上平铺 `*_grid` 散键。

#### Scenario: 任务接取格按任务键寻址

- **WHEN** 原子任务需要在 NPC 面板点击接取格
- **THEN** 运行层以原子任务 key 在锚点 `skills` 表中查到格子与动作类型

#### Scenario: 复活石传送板统一表达

- **WHEN** 复活石锚点提供多个目的地传送格
- **THEN** 每个目的地是 `skills` 表中 `action: teleport` 的条目，与任务接取格结构一致

### Requirement: 作业轨迹引用锚点

系统 SHALL 将刷怪、巡逻、采集等路线实体定位为作业轨迹。作业轨迹点位 SHALL 引用锚点或锚点上的交互实体；确需偏移时 SHALL 使用相对锚点的显式偏移。作业轨迹 SHALL NOT 内联绝对坐标，也 SHALL NOT 被用作锚点间纯导航流程。

#### Scenario: 作业轨迹点位解析

- **WHEN** 刷怪作业轨迹的点位引用某怪物锚点
- **THEN** 运行层从锚点解析坐标并按轨迹动作执行

#### Scenario: 纯导航不得写成作业轨迹

- **WHEN** 配置只需要表达从锚点 A 到锚点 B 的移动
- **THEN** 系统拒绝将其保存为作业轨迹，并提示改用移动事实

### Requirement: 占位事实显式标记

系统 SHALL 保留并展示世界事实中的 todo/缺失标记。被标记为 todo 的坐标、耗时、落点或连接 SHALL NOT 作为已确认事实参与自动导航；查询与校验结果 SHALL 明确指出缺项位置。

#### Scenario: todo 坐标的锚点不可用

- **WHEN** 某鱼点锚点坐标仍标记 todo
- **THEN** 自动导航不得把该锚点当作可用目的地，并在结果中提示缺失坐标

### Requirement: 用户层事实与出厂事实隔离

系统 SHALL 将出厂锚点、移动事实和作业轨迹保持只读；用户新增或 fork 的锚点/事实 SHALL 存于用户层 SQLite 配置库。用户层 id 与出厂 id 冲突时系统 SHALL 明确报错或要求用户逐条抉择，SHALL NOT 静默覆盖。

#### Scenario: 用户 fork 出厂锚点

- **WHEN** 用户以出厂鱼点锚点为模板创建用户锚点
- **THEN** 用户副本保存到用户库，后续引用指向用户副本，出厂锚点不变

#### Scenario: 升级后 id 冲突

- **WHEN** 程序升级新增的出厂锚点 id 与既有用户锚点 id 冲突
- **THEN** 加载时报错并提示用户改名或抉择，不静默覆盖任一方

### Requirement: 迁移期旧任务兼容

系统 SHALL 在世界模型收敛期间保留旧任务入口，并逐个迁移配置消费方。迁移未完成前，旧任务入口 SHALL 保持可运行或被明确标记为待迁移；不得在无声无提示的情况下改变其行为。

#### Scenario: 旧入口继续使用

- **WHEN** 某任务尚未迁移到新世界模型
- **THEN** 旧入口继续按既有行为运行，或启动前明确提示该任务待迁移

### Requirement: 锚点语义标签

系统 SHALL 允许锚点声明 `tags` 字符串列表作为语义属性。标签 SHALL 使用 ASCII 小写下划线命名且同一锚点内不得重复。实体注册表 SHALL 提供按标签枚举具体位置以及判断某个具体位置是否带标签的只读查询能力。

#### Scenario: 鱼点标签可查询

- **WHEN** `forest_city.fishing_spot` 与 `menethil.fishing_spot` 锚点声明 `tags: [fishing_spot]`
- **THEN** 实体注册表按 `fishing_spot` 查询能返回这两个具体位置，且非鱼点锚点不会被误判为鱼点

#### Scenario: 非法标签被拒绝

- **WHEN** 锚点 `tags` 不是字符串列表、标签不是 ASCII 小写下划线或同一锚点内重复
- **THEN** 实体注册表构建失败并指出非法标签

### Requirement: 规划位置按标签解析

确定性规划能力 SHALL 能按锚点语义标签表达位置约束。能力可用 `requires.position.any_tag` 声明可执行位置；规划器 SHALL 通过实体注册表把标签解析为具体锚点后再参与路径搜索，执行层 SHALL 按当前位置是否携带该标签复核前置。

#### Scenario: 新增鱼点自动进入候选

- **WHEN** 世界模型中另一个可钓鱼锚点新增 `fishing_spot` 标签
- **THEN** 不修改钓鱼目标或能力配置，规划器也能把该锚点作为候选鱼点

#### Scenario: 当前位置按标签复核

- **WHEN** 即将执行 `fishing_cast_once` 且当前位置不携带 `fishing_spot` 标签
- **THEN** 执行层判定位置前置失效并暂停，而不是继续抛竿
