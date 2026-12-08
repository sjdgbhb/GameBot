# Proposal

> **已废弃（2026-12-07）**：本变更不再实施。废弃原因与替代关系见 [DEPRECATED.md](DEPRECATED.md)。以下内容为历史设计稿，仅用于追溯。

## Why

`add-entity-registry` 建立了可查询的实体注册表（物品/层级/场景/锚点/路线/位置状态），但"跨场景移动 + 任务组合"仍写死在单个任务里：`ingame_special` 把"每日声望 → 走到鱼点 → 钓鱼"硬编码成一条流程。要组合出新任务（如只做森之城声望+钓鱼、黑石声望+森之城声望+钓鱼）只能复制改代码。目标：用户只写一个**编排配置文件**（声明起点 + 积木序列 + 参数覆盖），编排器自动在块间插入移动，实现任意任务组合。

## What Changes

- **积木契约**：任务配置声明 `requires`（开跑所需位置状态）/`results`（结束位置状态）；`requires` 可为字面量或由配置参数推出（如 fishing 由 `spot` 锚点推出，使积木可换钓点复用）
- **编排配置文件格式**（新任务形态）：`[this] start`（用户保证的初始位置）+ `blocks`（积木名有序列表）+ 沿用现有 extends/变体（`_玩家名`）/绝对寻址参数覆盖机制
- **编排器**（统一入口 `runner/orchestrator`）：认领窗口/set_client_size/bind_window/停止键/浮窗全归它管；运行循环 = 记账当前位置 → `covers(requires)` 判定 → 不满足则在路线图上规划路径并执行 → 校验 → 执行积木 → 记账 `results`；装载期做静态可达性校验（某积木 requires 从声明起点不可达 → 启动即报错）；积木失败即终止并提示用户重摆位置（不自动恢复，起点与传送落点均为确定性记账，不做位置探测）
- **路径规划**：三类边统一成图——①场景内路线（from/to 同场景）②传送边（teleport 条目带 `to`，自带接近段）③物品边（物品表 `landing` 自动生成，前置检查背包持有与 cd）；BFS 选路
- **现有任务脚本积木化**：剥离认领窗口/建 dm/浮窗等生命周期，暴露纯局内 run 接口，由编排器调度；旧任务入口保留薄封装等价于"单积木编排"
- **依赖项**：实体注册表路线模型修订（`from`/`to` 同场景、teleport 加 `to`、锚点可带坐标+walk_offset、npcs 自动成锚点、points 可选、`time`/`walk_mode` 上移至路线、落点锚点改名 `resurrection_stone`、新增传送圈出口锚点如 `forest_city.menethil_waygate`、补 `stigmata` 锚点）——**该修订在 `add-entity-registry` 变更内完成**（entity-registry 主 spec 未归档，不可由本变更修改其 delta）

## Capabilities

### New Capabilities
- `block-orchestration`：积木位置契约（requires/results）、编排配置文件格式（start/blocks/参数覆盖/变体）、编排器执行语义（记账、覆盖判定、路径规划、失败策略）、积木接口（纯局内 run、无窗口生命周期）

### Modified Capabilities
（无。entity-registry 为未归档 delta spec，其路线模型修订归入 `add-entity-registry` 变更。）

## Impact

- **代码**：新增 `src/GameBot/runner/orchestrator/`（或同级模块）；`runner/tasks/war3/jiubing2/**` 各任务改造为积木接口；`input_controller.walk_points` 复用；`entity_registry.py` 依赖修订后模型（含 `route_todos`/图的查询扩展）
- **配置**：`tasks/` 下新增编排文件类型（如 `tasks/orchestration/forest_reputation_fishing.toml`）；积木任务 TOML 增加 `requires`/`results`/`spot` 等契约字段；变体机制不变
- **环境**：主环境 `.venv`；不触碰 `.venv-dm`、大漠截图、dx 截图约束；输入注入沿用现有 `walk_points`/物品热键路径
- **回滚**：编排器为新增入口，旧任务入口保留薄封装；回退即恢复积木化改造前的任务入口
