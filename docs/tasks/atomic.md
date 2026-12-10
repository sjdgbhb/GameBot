# 原子任务

原子任务是可被其他任务复用的最底层任务单元。每个原子任务完成一次完整的“接取 → 执行 → 提交验证”流程。

源码位于 `src/GameBot/runner/tasks/war3/jiubing2/atomic/`，配置位于 `config/data/war3/jiubing2/tasks/atomic/`。

## 通用规则（AtomicTaskBase / AtomicLoopTask）

原子任务的循环不按“尝试次数”结束，而是按 `-rw` 确认的成功提交次数达标才结束；失败尝试不计数。

1. **执行间隔**
   - 怪物刷新秒数属于九兵游戏公共规则，集中配置在 `war3.jiubing2.respawn_time`：`normal = 60`、`elite = 120`、`boss = 300`。
   - 具体原子任务只声明 `respawn_type`（`normal` / `elite` / `boss`），不在任务配置里复制公共秒数。
   - 计时使用路线中第一个杀怪点的保守完成时间：该点 hard wait 与动作结束后记录，通常晚于真实击杀，宁可多等也不提前。原子杀怪路线必须且只能有一个 `first_kill: true` 点；配置加载时会强制校验。
   - 首次执行视为已刷新；之后接取或继续执行前都必须检查间隔，避免任务怪未刷新。
2. **进行中状态**
   - 接取前先用 `-rw` 检查同一任务是否已接取；已接取但未完成的任务继续完成，**不放弃重接**。
   - 进程重启或状态不确定时，也以 `-rw` 弹窗中的任务行作为权威状态。
3. **接取验证**
   - 是否接取成功只以 `-rw` 弹窗按任务名确认的结果为准，不再用 OCR 屏幕提示文本“已接取/已领取”判断。
   - 点击接取后必须再次用 `-rw` 按任务名确认；任务行未出现则本次接取失败。
   - 弹窗行中的 `当前/目标` 数量用于记录进度日志。
4. **提交验证**
   - 屏幕上的“前往任务发布者处完成任务”只用于提前中断杀怪路线，不作为最终完成判据。
   - 回到 NPC 后必须用 `-rw` 按任务名检查：任务行消失才表示提交成功并计数。
   - 任务行仍在且显示未完成：本次不成功、不计数，等待任务执行间隔后继续完成。
   - 任务行显示“已完成”但尚未消失：说明只剩提交未确认，下一轮直接补提交。

5. **交任务回程**（`return_mode`）
   - 默认（不声明）：作业轨迹末点必须是 NPC 附近步行点，杀怪完成后沿轨迹直接走回 NPC 交任务——适用于同区域任务。
   - `return_mode: navigate`：跨场景任务使用。作业轨迹末点停在杀怪终点，杀怪完成后由执行层调 `SceneNavigator.travel_to()` 按世界模型导航回 NPC（例如水晶矿区：米奈希尔传送卷轴 → 步行黑石城入口传送圈 → 传送进黑石城 → 小地图走到负责人）。前置：背包必须备有回程所需物品（如米奈希尔传送卷轴），由上游任务 inventory 保障；导航路径不存在时启动预检直接报错。

> `first_kill` 是路线点属性，是否标记取决于路线用途：会重复击杀同一批怪物的路线需要它，例如毒蛇、蛇蛋共享路线、小炎蛇、迅猛野兽、城门骚扰、刷装备；用途是避免第二轮到达同一杀怪点时怪物尚未刷新。`endless_main`、升级圣痕移动路线不是重复杀怪路线，因此没有、也不需要 `first_kill`。

## 迅猛野兽

- **类名**：`SwiftBeastTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/atomic/swift_beast.py`
- **配置**：`config/data/war3/jiubing2/tasks/atomic/swift_beast.yaml`
- **场景**：森之城
- **NPC**：月之女祭司狄安娜
- **刷新类型**：`respawn_type = "elite"`（公共规则 120 秒）

### 流程

走到狄安娜 → 接取前 `-rw` 检查 → 点击任务格 → 接取后 `-rw` 确认 → 沿路线清怪 → 回 NPC → 提交后 `-rw` 确认任务行消失。

## 城门骚扰

- **类名**：`GateHarassmentTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/atomic/blackstone_gate_harassment.py`
- **配置**：`config/data/war3/jiubing2/tasks/atomic/blackstone_gate_harassment.yaml`
- **场景**：黑石城
- **NPC**：守卫队长
- **刷新类型**：`respawn_type = "normal"`（公共规则 60 秒）

流程与迅猛野兽一致，仅 NPC、场景、路线点不同。任务进度行可显示数量（例如 `当前/目标`），运行层会用该数量辅助日志判断。

## 水晶矿区

- **类名**：`CrystalMiningTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/atomic/crystal_mining.py`
- **配置**：`config/data/war3/jiubing2/tasks/atomic/crystal_mining.yaml`
- **场景**：黑石城
- **NPC**：水晶矿区负责人（`blackstone_city.crystal_mining_leader`）
- **刷新类型**：`respawn_type = "normal"`（公共规则 60 秒）

使用 `crystal_mining` 矿区路线（p01→p13 一层/二层完整杀怪轨迹）。本任务是跨场景任务（矿区一层到二层后无法直接点小地图回城），声明 `return_mode: navigate`：杀怪结束后用米奈希尔传送卷轴回城，再经黑石城入口传送圈步行回负责人交任务，不走轨迹回程。

## 快速爆破

- **类名**：`QuickDemolitionTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/atomic/quick_demolition.py`
- **配置**：`config/data/war3/jiubing2/tasks/atomic/quick_demolition.yaml`
- **场景**：黑石城
- **NPC**：水晶矿区负责人（`blackstone_city.crystal_mining_leader`）
- **刷新类型**：`respawn_type = "normal"`（公共规则 60 秒）

与水晶矿区共享同一矿区、同一 `crystal_mining` 路线；组合方案中两个原子任务映射到同一路线片段。

## 毒蛇

- **类名**：`VenomousSnakeTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/atomic/venomous_snake.py`
- **配置**：`config/data/war3/jiubing2/tasks/atomic/venomous_snake.yaml`
- **场景**：卡米村
- **NPC**：村民杰菲特
- **技能格**：`[1, 1]`
- **刷新类型**：`respawn_type = "normal"`（公共规则 60 秒）

路线第一个杀怪点是“毒蛇1”（`first_kill: true`），不是路线第一个点“农场上部”。

## 蛇蛋

- **类名**：`SnakeEggTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/atomic/snake_egg.py`
- **配置**：`config/data/war3/jiubing2/tasks/atomic/snake_egg.yaml`
- **场景**：卡米村
- **NPC**：村民杰菲特
- **技能格**：`[1, 2]`
- **刷新类型**：`respawn_type = "normal"`（公共规则 60 秒，共享毒蛇刷新）

蛇蛋与毒蛇共用 `routes/venomous_snake.yaml`；农场共 6 只毒蛇，大概率完成，小概率会差一两个。未完成时任务继续保留，等待执行间隔后再走路线，不放弃重接。

## 小炎蛇（LV4）

- **类名**：`LittleFlameSnakeTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/atomic/little_flame_snake.py`
- **配置**：`config/data/war3/jiubing2/tasks/atomic/little_flame_snake.yaml`
- **场景**：卡米村
- **NPC**：村民杰菲特
- **技能格**：`[1, 3]`
- **刷新类型**：`respawn_type = "boss"`（公共规则 300 秒）
- **前置要求**：本局必须完成至少一次毒蛇才能接取

### 前置机制

- `LittleFlameSnakeTask.prerequisite_done` 类属性默认 `False`
- `MultiAtomicLoopTask` 在毒蛇经 `-rw` 确认提交后设置为 `True`
- 接取前检查该标志，未完成则跳过新接取；已遗留接取的小炎蛇仍继续完成

## 关键配置

| 配置项 | 说明 |
|--------|------|
| `route` | 执行路线实体引用；路线点由配置引擎注入为 `points` |
| `return_mode` | 交任务回程方式；缺省为沿轨迹步行回 NPC，`navigate` 表示杀怪完成后调场景导航器回 NPC（跨场景任务） |
| `first_kill` | 路线点标记：第一个杀怪点；点位执行完成后记录保守计时起点 |
| `respawn_type` | 首杀/任务怪物类型；实际秒数读九兵公共规则 `war3.jiubing2.respawn_time` |
| `approach.walk_mode` / `approach.walk_time` | 接近任务 NPC 的走法与等待时间；当前所有原子任务统一为 `walk_mode = 0`、`walk_time = 1` |
| 路线点 `actions` | 战斗行为（自动攻击/技能动作按路线点显式编排） |

## 被谁复用

| 上游任务 | 原子任务 |
|----------|----------|
| `ForestReputationTask` | `SwiftBeastTask` |
| `BlackstoneReputationTask` | `GateHarassmentTask` 或 `CrystalMiningTask` + `QuickDemolitionTask`（按 variant） |
| `UpgradeStigmataTask` | `GateHarassmentTask` / `CrystalMiningTask` / `QuickDemolitionTask`（按机会任务配置） |
| `PersonalAchievementTask` | `VenomousSnakeTask` + `SnakeEggTask` + `LittleFlameSnakeTask` |
