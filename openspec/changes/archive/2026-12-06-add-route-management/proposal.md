# Proposal: add-route-management（统一路线管理）

## Why

路线数据目前散在各任务 TOML 内联定义（`endless_single` 等任务的 `[[this.points]]`、`patrol_loot` 的 `route_presets`），而 `add-entity-registry` 又引入了场景导航路线（`edges.routes.<id>`）——两类路线无统一管理界面，任务间无法复用路线，多开场景下不同方案需要不同路线时只能靠整段复制（TOML 数组整体替换语义），改一处漏一处。随着 `config-ui-redesign` 的用户层（SQLite）落地，需要把路线提升为一等实体：**系统路线只读、用户路线可编辑、任务按名引用**。

## What Changes

- **路线提升为独立命名实体**：统一涵盖两类——执行路线（点位+动作序列，刷怪/巡逻用）与导航路线（场景内锚点间移动，`add-entity-registry` 已建）。每条路线有稳定 id + 显示名
- **系统路线落 TOML 出厂层**：存量任务内联 `[[this.points]]` 与 `route_presets` 迁移为 `config/data/war3/jiubing2/routes/` 下的系统路线文件，只读，作为 fork 模板（**BREAKING**：任务 TOML 的内联 points 段删除，改为 `route = "<路线id>"` 引用）
- **用户路线落 SQLite 用户层**：依赖 `config-ui-redesign` 的用户库。用户路线可增删改、随用户库备份导出/导入；禁止与系统路线同名（不做同名覆盖，避免升级后行为静默变化）
- **任务按名引用路线**：任务配置以 `route` 键引用路线 id；方案（profile）/账号/task 各级作用域可通过现有补丁机制改引用目标，实现"同一任务不同玩家跑不同路线"的多开隔离——隔离靠引用不同实体，不靠复制副本
- **fork 流转**：任务页内"以系统路线为模板创建"= 复制内容存为用户路线 + 自动切换当前引用；也支持空白自定义新增
- **统一路线管理界面**：一级菜单新增"路线"入口，路线列表（系统区只读/用户区可编辑分组）、编辑、重命名、删除；删除前检查引用，被引用的路线禁止删除或要求先解除
- **任务页就地编辑**：路线编辑器保留在任务页内（UI 原型已定稿的卡片流形态），顶部显示当前引用的路线；编辑被多个任务/方案共享的路线时，**编辑前展示受影响任务清单**（纯提示，无需确认）：
  ```
  修改后将影响以下任务：
  1、...
  2、...
  ```
- **导航路线纳入同一界面**：两类路线统一建模、分组管理；导航路线的点位结构（锚点引用/传送条目）与执行路线（坐标+动作流）在编辑器内按类型区分呈现

## Capabilities

### New Capabilities

- `route-management`: 路线实体管理——系统/用户双层路线存储、路线引用解析、fork/CRUD、引用完整性检查（删除保护）、共享编辑影响提示、执行路线与导航路线的统一建模

### Modified Capabilities

（无——现有已归档 specs 仅 `claim-registry`/`window-claim`，本变更不涉及；`add-entity-registry`/`config-ui-redesign` 尚未归档，与它们的衔接关系记录在 design.md）

## Impact

- **配置系统**：`src/GameBot/config/data/war3/jiubing2/routes/` 新增系统路线 TOML；任务 TOML 内联 points 删除改引用；配置构建期增加路线引用解析步骤
- **用户层**：`config-ui-redesign` 的 SQLite 用户库新增路线实体存储（用户路线是实体而非 dot-path 补丁——路线本身有 id/名/内容，不是某个叶子值的覆盖）
- **任务运行层**：`endless_single`、`patrol_loot`、atomic 系列等读 `points` 的任务改为消费解析后的路线数据；`achievements/personal` 作为多原子编排按接取结果动态组合原子路线；`patrol_loot` 的 `route_presets`/`route_scheme` 机制废弃并入统一引用
- **Web/config_ui 端**：路线 CRUD/fork/引用检查 API；路线管理页 + 任务页编辑器接入引用模型 + 影响范围提示
- **依赖顺序**：本变更依赖 `config-ui-redesign`（SQLite 用户层、方案机制）与 `add-entity-registry`（导航路线模型）先行落地；实施顺序在 design.md 明确
- **环境**：仅主环境 `.venv`（配置解析、FastAPI、SQLite、前端）；不触碰 `.venv-dm`/dm_bridge，不涉及输入注入或截图，与"双环境隔离""禁止 dx 截图"约束无冲突
- **回滚思路**：迁移为一次性机械转换，迁移前 git 分支整体保留旧内联配置；系统路线 TOML 与任务引用为纯配置层改动，可整体回退；用户路线在 SQLite 独立于代码，代码回退不影响用户数据
