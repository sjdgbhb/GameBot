# Design

## Context

现状（详见 proposal.md 的 Why，此处只列设计依赖的事实）：

- 执行路线内联在任务 TOML：`endless_single`/`atomic/*`/`achievements/personal` 的 `[[this.points]]`（点位含 desc/scene/coords/mini_coords/time/walk_mode/actions，动作分 item/skill/msg），`patrol_loot` 额外有 `route_presets`（多预设）+`route_scheme`（选择器）+用户 `points` 覆盖的三层机制
- 导航路线已由 `add-entity-registry`（28/29，接近完成）建立：场景 TOML 的 `[this.edges.routes.<id>]`，`from`/`to` 为同场景锚点，`<场景>.<路线id>` 引用，EntityRegistry 提供 `route(ref)`/`routes_from(state)`
- `config-ui-redesign`（0/33，未实施）将建立：SQLite 用户库、四级作用域补丁、方案（profile）机制、配置 UI 原型（`config_ui/frontend`，路线卡片编辑器已定稿——节点卡片流、动作 chips、拖拽排序）
- 运行层任务直接 `cfg.get("points")` 消费点位（patrol_loot 优先用户覆盖 points）

**硬依赖顺序**：`add-entity-registry` 完成 → `config-ui-redesign` 落地（SQLite 用户层 + 方案机制）→ 本变更。本变更的用户路线存储、方案级引用切换都建立在 redesign 的基础设施上，提前实施等于重造用户层。

## Goals / Non-Goals

**Goals:**
- 路线成为全局唯一命名空间下的一等实体，任务经引用消费，消灭内联 points 副本
- 系统/用户双层：系统路线 TOML 只读，用户路线 SQLite 可编辑，fork 流转自动切换引用
- 执行路线与导航路线在管理界面统一呈现、按类型分组编辑
- 引用完整性：删除保护、撞名检测、共享编辑影响提示

**Non-Goals:**
- 不改变路线的执行语义（走点/动作/等待等行为与原内联定义完全等价）——本变更是数据组织与管理的重构，不是行为变更
- 不实现路线的逐点合并/参数化覆盖（TOML 数组整体替换语义天然排斥，隔离靠 fork 成不同实体）
- 不做"同方案不同英雄不同路线"的 hero 维度（redesign 已明确否决，需要时未来加 scope 维度）
- 导航路线的运行时执行逻辑（EntityRegistry/`walk_points`）不重写，仅扩展读取用户层

## Decisions

### 1. 统一命名空间，id 点分两段式

路线 id 全局唯一，沿用 entity-registry 的点分惯例：导航路线为 `<场景>.<路线id>`（如 `forest_city.diana`），执行路线为独立语义名（如 `endless_main`、`patrol_strange_land_right`）。系统与用户路线共享同一命名空间——靠"用户路线不得与系统路线撞名"的约束保证无优先级歧义，解析时无需定义层间优先级。

替代方案（已否决）：系统/用户双命名空间 + 用户覆盖同名——升级系统路线后用户行为静默变化，排查困难，用户已明确否决。

### 2. 存储各从其主，管理统一建模

- **系统执行路线**：新增 `config/data/war3/jiubing2/routes/` TOML 目录，一文件一路线、文件名即路线 id，结构即现有 points 数组加 `name`/`type="execution"` 元数据
- **系统导航路线**：**保持在场景 TOML 的 `edges.routes`**——它们是场景拓扑的有机部分（from/to 锚点、传送边同场景内聚），entity-registry 7.1 刚按此模型返工，不应再翻烧饼。统一体现在管理模型与 UI，不是物理位置
- **用户路线（两类）**：SQLite 用户库新增 `routes` 表（id/显示名/类型/内容 JSON blob）。用户路线是**实体**而非 dot-path 补丁——不入 redesign 的 `overrides` 表；fork 后完全独立，不记录来源模板；作为用户数据纳入配置库导出/导入备份，冲突沿用逐条抉择语义

替代方案（已否决）：导航路线也抽到 routes/ 目录——割裂场景文件五段式内聚结构，与 entity-registry 既定模型冲突。

### 3. 引用解析在配置构建期完成，运行层零感知

任务配置写 `route = "<id>"`。配置构建（`config-resolution` 应用补丁完成后）增加路线解析步骤：按 id 查系统层 → 查用户层 → 都不存在则报错（指明任务名与缺失 id）；命中则将路线点位内容注入任务视图约定键（执行路线注入 `points`，导航路线仍由 EntityRegistry 消费）。运行层任务代码基本不改——`cfg.get("points")` 继续有效，只是数据来源从 TOML 内联变为解析注入。`patrol_loot` 的 `route_presets`/`route_scheme`/用户 points 三层机制废弃，迁移为：每个 preset 抽为独立系统路线，`route_scheme` 的语义由 `route` 引用本身承担。

用户导航路线的运行时可见性：EntityRegistry 构建时合并用户层导航路线（同 id 唯一约束保证无歧义），`route(ref)` 查询对用户层透明。

### 4. 方案/账号级隔离走引用补丁，不走内容补丁

"善木木跑路线 A、岁月神偷跑路线 B"= 两个方案各自的补丁把 `route` 键指向不同路线 id。路线**内容**永远不在补丁里出现——这是本设计最重要的一条边界：补丁只改引用，内容只能在路线实体上编辑。如此"编辑入口可以在任务页（易用性），数据归属永远在路线实体（一致性）"两者兼得。

### 5. 影响范围提示 = 引用反查

UI 进入路线编辑前调引用反查 API：扫描全部任务配置（系统层 `route` 键）+ 全部方案/账号补丁（`route` 路径的补丁）+ 基任务继承链，列出引用方。引用计数同时用于路线列表展示与删除保护。删除保护在 API 层强制（不止 UI 提示），防止绕过。

### 6. 迁移为一次性机械转换，不做双轨兼容

与 redesign 同一原则：迁移工具把存量内联 points 抽为系统路线（id 按语义命名，如 endless_single 的 points → `endless_main`），任务 TOML 改写为引用；`user_configs.json` 中的 points 覆盖由 redesign 迁移工具转为用户路线实体；旧内联机制直接移除不并行。回滚靠 git 分支整体回退，用户路线在 SQLite 不受代码回退影响。

## Risks / Trade-offs

- [依赖链长：entity-registry → redesign → 本变更，redesign 未启动导致本变更长期阻塞] → tasks 分两阶段：阶段一（配置层迁移 + 引用解析 + 运行层适配）不依赖 SQLite，可基于纯 TOML 先行；阶段二（用户路线存储/UI/fork/提示）待 redesign 落地后实施。spec 行为不受影响，仅实施排序
- [导航路线用户编辑的实际价值存疑（拓扑是地图事实）] → 统一建模成本不高且用户已明确选择；编辑入口可做但预期低频，不影响执行路线主线价值
- [执行路线跨场景（原型 scene 字段为必选编辑维度）而导航路线单场景，类型差异导致编辑器两套形态] → 编辑器按类型分形态是已接受成本；scene 字段目前在真实配置中并不存在（原型保留维度），迁移时需决定保留或丢弃——记录为 Open Question
- [系统路线升级（包更新修正点位）与用户 fork 后的副本脱节：fork 后系统修正不再传导] → 这是 fork 语义的固有代价；用户路线创建后即独立实体，允许编辑到与模板面目全非，因此不记录来源模板，也不做自动合并或追溯

## Migration Plan

1. 阶段一（纯 TOML，可在 redesign 前实施）：建 routes/ 目录 → 迁移全部内联 points/presets 为系统路线 → 任务 TOML 改引用 → 配置构建加解析 → 运行层适配验证（行为等价性用 `config dump` 前后对比验证）
2. 阶段二（redesign 落地后）：SQLite routes 表 → 引用反查/删除保护 API → UI 路线管理页 + 任务页接入 + fork 流转 + 影响提示 → user_configs.json 旧覆盖迁移
3. 回滚：每阶段 git 可整体回退；阶段二用户数据独立存放不受影响

## Open Questions

- 用户导航路线是否需要支持"新建"（而非仅 fork 系统路线修正）：锚点引用依赖场景拓扑，空白新建导航路线的 UI 复杂度待评估，可阶段二再定

## 实施定论（阶段一，2026-12-02）

- **`scene` 字段不入 schema**：运行层（endless_runner/patrol_loot/base 等）均不消费 scene，按 config-ui-design §7"死参数零容忍"原则不写入 TOML；原型编辑器如保留该维度，仅作 UI 展示元数据，不落配置
- **路线文件一文件一路线**：文件名即路线 id，与 `war3.jiubing2.routes.<id>` 配置名一一对应，加载语义最简单；实施中按此落地
- **路线文件须声明 `extends = []`**：resolver 强制所有配置声明 extends，空声明即"纯数据无依赖"的显式表达；非空 extends 在注入时拒绝
- **迁移结果**：初始迁移为 11 条系统执行路线，迁移前后 9 个任务的有效 points 逐字段相等；后续按用户确认的实体归属去重后，最终为 9 条系统执行路线（endless_main/atomic×4/patrol×3/upgrade_stigmata）。唯一有意行为修正是物品名统一为物品表 canonical 名 `水晶（黄）`
- **个人成就路线组合**：`personal` 不是独立路线实体，而是编排层对原子任务路线的动态组合；蛇蛋与毒蛇共用 `venomous_snake` 路线（因此 `venomous_snake` 补齐毒蛇6），小炎蛇保留独立 `little_flame_snake` 路线。运行层按本轮接取任务组合路线：同一路线只走一次、中间路线去掉最终返程点、相同交界点去重；`first_kill` 由路线点声明，组合层展开为 `interval_start` 任务 key
- **scene 无关发现**：`scene_navigator.tp_to_patrol_area` 是零调用死代码，与 route_presets 的 route_scheme 语义无关（后者已随 patrol_loot 简化移除），留待后续清理
- **物品名修正**：endless 路线 actions 与 hxd 物品栏原先引用的 `水晶` 在 items 表中不存在；迁移时统一修为 canonical 名 `水晶（黄）`
