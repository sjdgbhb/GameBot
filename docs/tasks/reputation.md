# 声望任务

## 每日声望

- **类名**：`DailyReputationTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/reputation/daily_reputation.py`
- **配置**：`config/data/war3/jiubing2/tasks/reputation/daily_reputation.yaml`
  （黑石城/森之城/转场段都在 `this.orchestration` 下，无独立城市 YAML）
- **运行命令**：`uv run python -m GameBot.runner.tasks.war3.jiubing2.reputation.daily_reputation`
- **依赖**：黑石城/森之城原子任务、`war3.jiubing2.scenes.menethil`、`kk`

### 功能

顺序编排：黑石城声望 → 黑石城到森之城转场段 → 森之城声望，各做到目标声望。
`orchestration.blackstone.enabled` / `orchestration.forest.enabled` 可分别开关两段；
`orchestration.transfer_to_forest.enabled=false` 表示玩家已自行处理好位置，编排层不再自动转场。

### 城市任务方案

城市段用 `selected + variants[]` 选择本轮执行的任务方案。每个方案声明
`atomic_tasks` 与 `route_segments`：共享刷新的多个原子任务映射到同一路线片段，位置分散的组合使用独立组合路线。

- 黑石城 `selected`：
  - `gate_harassment`：城门骚扰
  - `mining_demolition`：水晶矿区 + 快速爆破（同一矿区，共享 `crystal_mining` 路线）
- 森之城 `selected`：
  - `swift_beast`：迅猛野兽

### 流程

1. 执行 `BlackstoneReputationTask.run()`（内部自行绑定窗口与循环）
2. 编排层按 `orchestration.transfer_to_forest.destination` 调 `SceneNavigator.travel_to()`：
   导航图自动搜索 `blackstone_city.* → forest_city.diana` 的路径。当前拓扑下推导为
   `forest_entrance_scroll` → `menethil.forest_waygate` 传送边 → `menethil_waygate_to_diana` 步行路线，
   直接到狄安娜附近，避免刚到森之城传送圈就用接任务的短 `walk_time` 点击 NPC
3. 执行 `ForestReputationTask.run(skip_travel=True)`，避免重复转场

`travel_to()` 按成本（边耗时）+ 边数自动选路并逐边执行；`ForestReputationTask` 独立运行时
也用同一目的地 `forest_city.diana` 先自动转场，配置不再维护 `steps` 步骤清单。

组合路线的完成提示处理：本轮只有一个活跃原子任务时，通用完成文本可以安全提前中断杀怪点等待；
中断后仍按路线末点完整走回 NPC（`return_mode=navigate` 的跨层任务改走导航回程），再进入提交验证。
多个活跃任务共享路线时，通用完成文本无法归属到具体任务，保持保守 hard wait。

## 黑石城声望

- **类名**：`BlackstoneReputationTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/reputation/blackstone_reputation.py`
- **配置**：`daily_reputation.yaml` 的 `this.orchestration.blackstone` 段
- **运行命令**：`uv run python -m GameBot.runner.tasks.war3.jiubing2.reputation.blackstone_reputation`
- **继承**：`MultiReputationTask` → `MultiAtomicLoopTask` / `AtomicLoopTask`

### 功能

每日声望上限默认 150。每次成功提交后按原子任务自身 `reputation_per_run` 加权累计声望；
组合方案同一轮提交多个任务时，各任务收益分别计入。根据当前 `selected` variant 循环执行城门骚扰，或水晶矿区 + 快速爆破组合。

## 森之城声望

- **类名**：`ForestReputationTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/reputation/forest_reputation.py`
- **配置**：`daily_reputation.yaml` 的 `this.orchestration.forest` 段
- **运行命令**：`uv run python -m GameBot.runner.tasks.war3.jiubing2.reputation.forest_reputation`
- **继承**：`MultiReputationTask` → `MultiAtomicLoopTask` / `AtomicLoopTask`

### 功能

每日声望上限默认 150。每次成功提交后按原子任务自身 `reputation_per_run` 加权累计声望；
组合方案同一轮提交多个任务时，各任务收益分别计入。根据当前 `selected` variant 循环执行迅猛野兽。

## 关键配置

| 配置项 | 说明 |
|--------|------|
| `orchestration.blackstone.enabled` / `orchestration.forest.enabled` | 是否执行黑石城 / 森之城声望段 |
| `orchestration.<city>.selected` | 当前城市任务方案 key |
| `orchestration.<city>.variants[]` | 可选任务方案：`key/label/atomic_tasks/route_segments` |
| `orchestration.transfer_to_forest.enabled` | 黑石城完成后是否自动转场至森之城 |
| `orchestration.transfer_to_forest.destination` | 转场目的地（默认 `forest_city.diana`），路径由导航图自动推导 |
| `target_reputation` | 声望上限（默认 150） |
| `reputation_per_run` | 城市级声望收益缺省值；实际优先使用各原子任务配置的 `reputation_per_run`（城门骚扰 5，迅猛野兽/水晶矿区/快速爆破 10），编排 `atomic_tasks[]` 单项还可临时覆盖 |
| `orchestration.<city>.loop.interval` | 城市子任务两轮之间的间隔；怪物刷新等待由原子任务按首杀点控制 |
| `clear_nearby_probability` | 每个路线点清理附近物品的概率（子任务共用） |

> 绑定模式：原子任务 `blackstone_gate_harassment` 把 `war3`/`kk` 补丁成
> `background`；`daily_reputation.yaml` 用 `war3`/`kk` 段改回 `foreground`
> （后加载覆盖）。改模式时直接改这两个段。

## 继承关系

```
AtomicLoopTask（窗口绑定、OCR 预热、单原子任务循环）
└── MultiAtomicLoopTask（多原子任务编排循环）
    └── MultiReputationTask（按实际提交的原子任务声望收益加权累计 + variant 消费）
        ├── BlackstoneReputationTask
        └── ForestReputationTask

DailyReputationTask（独立编排类：黑石城 → 自动寻路转场 → 森之城）
```
