# Spec Delta

## Purpose

定义配置组合的职责边界：继承用于覆盖与任务编排，共享世界对象以实体引用或显式派生接入；任务闭包只携带任务实际消费的平台配置，同时保持用户补丁、配置 UI 与自动校验的一致行为。

## ADDED Requirements

### Requirement: 继承与引用职责分离

系统 SHALL 将 `extends` 限定为分层覆盖、任务变体与任务编排的组合机制；对地图、平台、场景、物品、英雄、路线等共享世界对象，系统 SHALL 通过实体引用、稳定 key 或显式派生接入所需部分，MUST NOT 要求任务为读取少量共享数据而继承整个无关命名空间。

#### Scenario: 任务只需要物品栏快捷键

- **WHEN** 一个局内任务只需要物品栏格子快捷键，且不执行 KK 大厅/房间操作
- **THEN** 系统 SHALL 通过快捷键实体派生 `hero.inventory_slots`
- **AND** 该任务闭包 MUST NOT 因快捷键需求包含完整 KK 平台配置

#### Scenario: 任务变体覆盖参数

- **WHEN** 一个任务变体沿用基任务的大部分值并只覆盖少数字段
- **THEN** 系统 SHALL 允许变体通过 `extends` 继承基任务
- **AND** 变体未覆盖的任务参数 SHALL 沿继承链生效

### Requirement: KK 平台配置按实际消费进入闭包

系统 SHALL 仅在任务运行时需要执行 KK 平台操作时将完整 `kk` 命名空间纳入该任务闭包；不执行 KK 平台操作的局内任务闭包 MUST NOT 包含完整 `kk` 命名空间。当前需要保留完整 `kk` 闭包的任务 SHALL 至少包括多局流程 `endless` 与 `game_count`。

#### Scenario: 多局任务保留 KK 配置

- **WHEN** 加载 `war3.jiubing2.tasks.endless.endless` 或 `war3.jiubing2.tasks.others.game_count`
- **THEN** 配置闭包 SHALL 包含完整 `kk` 平台操作配置
- **AND** 多开/认领相关的 PID/PPID 过滤与 per-hwnd 命名互斥锁前提 SHALL 保持不变

#### Scenario: 局内任务不携带 KK 平台配置

- **WHEN** 加载不执行 KK 平台操作的局内任务（如钓鱼、定时退出、声望、风龙或原子任务）
- **THEN** 配置闭包 MUST NOT 包含完整 `kk` 平台操作配置
- **AND** 闭包缺失 `kk` MUST NOT 影响该局内任务读取英雄物品栏快捷键

### Requirement: 物品栏快捷键是独立共享实体

系统 SHALL 将物品栏格子到快捷键的默认映射提供为独立的 `kk.hotkeys.inventory_slots` 配置实体。加载需要英雄物品栏的任务时，系统 SHALL 在英雄未显式配置 `inventory_slots` 的情况下把该默认映射派生到 `hero.inventory_slots`；英雄或任务配置显式提供 `inventory_slots` 时 SHALL 优先使用显式配置。

#### Scenario: 无完整 KK 闭包仍可解析快捷键

- **WHEN** 一个局内任务闭包不含完整 `kk` 命名空间但包含英雄物品栏
- **THEN** 系统 SHALL 从 `kk.hotkeys.inventory_slots` 派生默认 `hero.inventory_slots`
- **AND** 下游消费方 SHALL 继续只读取 `hero.inventory_slots`

#### Scenario: 显式快捷键覆盖默认实体

- **WHEN** 英雄或任务配置显式提供 `hero.inventory_slots`
- **THEN** 系统 SHALL 保留显式值
- **AND** 系统 MUST NOT 用 `kk.hotkeys.inventory_slots` 覆盖显式值

#### Scenario: 用户补丁调整默认快捷键实体

- **WHEN** 用户补丁修改 `kk.hotkeys.inventory_slots`
- **THEN** 系统 SHALL 在补丁应用完成后派生 `hero.inventory_slots`
- **AND** 未显式配置 `hero.inventory_slots` 的任务 SHALL 使用补丁后的默认映射

### Requirement: 配置 UI 与闭包边界一致

系统 SHALL 仅在当前方案任务闭包含完整 `kk` 命名空间时，把 `kk.bind_mode` 作为可编辑全局字段暴露并保存；闭包不含完整 `kk` 时，配置 UI MUST NOT 生成或写入 `kk.bind_mode` 补丁。`war3.bind_mode` 与默认难度等其他全局字段 SHALL 继续按各自命名空间的实际存在性读写。

#### Scenario: 多局方案编辑 KK 绑定模式

- **WHEN** 用户编辑闭包含完整 `kk` 的多局任务方案
- **THEN** 配置 UI SHALL 展示并保存 `kk.bind_mode`
- **AND** 保存结果 SHALL 写入与 `kk.bind_mode` 对应的用户补丁路径

#### Scenario: 局内方案不写 KK 绑定模式

- **WHEN** 用户编辑闭包不含完整 `kk` 的局内任务方案
- **THEN** 配置 UI MUST NOT 暴露有效的 `kk.bind_mode` 编辑入口
- **AND** 保存 MUST NOT 新建 `kk.bind_mode` 用户补丁

### Requirement: 用户补丁路径迁移与失效保护

系统 SHALL 使用版本化路径迁移把既有 `kk.inventory_slots` 用户补丁改写为 `kk.hotkeys.inventory_slots`。迁移冲突或配置路径删除时，系统 SHALL 按既有失效补丁机制标记为 orphaned 并暴露给用户处理，MUST NOT 静默删除用户补丁记录。

#### Scenario: 快捷键补丁自动迁移

- **WHEN** 用户库中存在 active 的 `kk.inventory_slots` 补丁并升级到包含本变更的版本
- **THEN** 系统 SHALL 将补丁路径改写为 `kk.hotkeys.inventory_slots`
- **AND** 补丁值与作用域 SHALL 保持不变

#### Scenario: KK 绑定模式补丁失去闭包目标

- **WHEN** 某任务闭包不再包含完整 `kk`，且用户库中仍存在该任务上下文相关的 `kk.bind_mode` 补丁
- **THEN** 系统 SHALL 按补丁校验规则将其判定为失效或 orphaned
- **AND** 系统 MUST NOT 静默删除该补丁记录

### Requirement: 配置闭包守卫防复发

系统 SHALL 提供自动校验，在任务通过绝对寻址段写入闭包外节点、或任务闭包是否包含完整 `kk` 与任务是否实际执行 KK 平台操作不一致时失败。校验结果 SHALL 能在开发环境本地复现，并覆盖全部 `tasks/` 下任务配置。

#### Scenario: 绝对寻址段属主不在闭包

- **WHEN** 任务配置文件写入的绝对寻址段只能由未进入该任务闭包的文件提供
- **THEN** 配置 lint SHALL 报告错误
- **AND** 校验 MUST NOT 因闭包偶然带入无关命名空间而通过

#### Scenario: KK 依赖与任务行为不一致

- **WHEN** 任务闭包含完整 `kk` 但任务不执行 KK 平台操作，或任务执行 KK 平台操作但闭包不含完整 `kk`
- **THEN** 自动化测试 SHALL 失败
- **AND** 失败信息 SHALL 指明任务名与不一致方向

### Requirement: 配置路径兼容性边界

除 `kk.inventory_slots` 迁移为 `kk.hotkeys.inventory_slots` 外，系统 SHALL 保持既有配置点路径不变。本变更 MUST NOT 重命名或删除其他任务、英雄、场景、war3、base 或 KK 平台操作配置路径。

#### Scenario: 非快捷键配置路径保持不变

- **WHEN** 对迁移后的配置树读取除 `kk.inventory_slots` 外的既有配置点
- **THEN** 配置系统 SHALL 继续通过原有点路径返回有效值
- **AND** 用户补丁中这些路径 SHALL 继续按原路径校验
