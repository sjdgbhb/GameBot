# 钓鱼任务

## 基本信息

- **类名**：`FishingTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/others/fishing.py`
- **配置**：`config/data/war3/jiubing2/tasks/others/fishing.yaml`
- **运行命令**：`uv run python -m GameBot.runner.tasks.war3.jiubing2.others.fishing`
  （或 `uv run python main.py fishing`）
- **依赖**：`war3.jiubing2` + `kk`（鱼竿在任务 `[hero]` 段的 inventory 里配置）
- **多开变体**：`fishing_<玩家名>.yaml`（`this.target_player` + `war3`/`kk`
  `bind_mode="background"`），启动 `... others.fishing fishing_善木木`；
  认领失败任务直接停止

## 功能

自动抛竿钓鱼：填充条循环稳定（实测约 3s），用红色像素突增标记红出现时刻；
首次突增只作锚点，锚点后等待配置中的固定周期 `check.red_period` 再按 `s` 收竿。

## 流程

1. 绑定窗口（`bind_mode` 默认后台），设置客户端尺寸
2. 循环抛竿：
   - F1×2 居中视角 → 移动到 `hook_coords` → 按物品栏快捷键（鱼竿）→ 左键点击
   - 轮询统计检测区域内红色像素，突增达到 `hook_count_jump` 视为红出现锚点
   - 锚点后等待 `red_period` 并按 `s` 收竿
   - 每次收竿后按 `clear_nearby_probability` 概率发送清屏指令
3. 达到 `loop.count` 抛竿次数后停止

## 关键配置

| 配置项 | 说明 |
|--------|------|
| `loop.count` | 最大抛竿次数 |
| `loop.interval` | 每次钓鱼间隔（秒） |
| `hook_coords` | 抛竿点击坐标 |
| `is_test_check` | 测试模式：抛竿后框选检测区域，用于校准 `status_area_coords` |
| `clear_nearby_probability` | 每次收竿后清理附近物品的概率（0~1） |
| `check.status_area_coords` | 中钩检测区域 |
| `check.hook_color` / `check.hook_delta_color` | 找色颜色与每通道容差 |
| `check.red_period` | 红出现周期（秒），按实测值配置 |
| `check.hook_count_jump` | 红像素突增阈值 |
| `check.hook_timeout` / `check.hook_check_interval` | 中钩等待超时 / 轮询间隔 |

> 钓鱼快捷键不写配置：由 `hero.inventory` 中鱼竿所在格子经 `inventory_slots`
> 映射得到。

## 停止条件

- 达到 `loop.count` 抛竿次数
- 收到停止信号（小键盘减号 / 浮窗 ✕ 按钮）

## 钓鱼规划模式（新入口）

- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/others/fishing_planning.py`
- **执行层**：`src/GameBot/runner/planning/executor.py`
- **配置**：`config/data/war3/jiubing2/tasks/others/fishing_planning.yaml` + `config/data/war3/jiubing2/planning.yaml`
- **运行命令**：`uv run python -m GameBot.runner.tasks.war3.jiubing2.others.fishing_planning --profile <方案名或id>`
- **手动在鱼点启动**：追加 `--at-tag fishing_spot`（无需知道锚点 id）；也可精确注入 `--position forest_city.fishing_spot` 或 `--position menethil.fishing_spot`
- **离线审阅**：`uv run python -m GameBot.runner.planning review --position tavern.spawn`

### 规划模式启动位置担保

1. **用户已手动移动到鱼点，但不知道锚点 id**：启动时传入 `--at-tag fishing_spot`，或在 Web 启动确认框勾选
   “英雄已经在鱼点”。系统把当前位置记为 `tag:fishing_spot` 形式的用户输入高可信语义事实；规划器发现钓鱼前置
   已经满足后直接生成重复抛竿步骤，不消耗传送卷轴，执行层也不再查询具体锚点来复核该位置前置。
2. **用户愿意提供精确锚点**：仍可传入 `--position <鱼点状态>`。它与 `--at-tag` 互斥，适合调试或脚本调用方
   已经明确知道当前位置的场景。
3. **无人值守或作为组合任务子阶段**：不传位置担保时使用 `planning.execution.initial_position`
   的默认起点（当前为 `tavern.spawn`），组合任务也可以向执行层传入更准确的当前位置。此时规划器
   会根据世界模型补齐移动前置，需要路径所需的传送卷轴、路线和传送圈事实。

`--at-tag` 是通用机制：后续其他任务也可以用位置语义标签担保“已在任务要求的起始位置”，不要求用户理解
世界模型锚点命名；Web 启动页会把该机制翻译成面向具体任务的确认文案。运行过程中不做任何交互式位置询问。

钓鱼能力本身只要求鱼竿；传送卷轴只是移动资源。默认物品栏同时声明卷轴和鱼竿，是为了覆盖
“从默认起点自动前往鱼点”的场景，并不代表每次抛竿都必须使用卷轴。若账号实际背包不同，
仍应通过方案/补丁配置调整物品栏。

规划模式不写死“移动到哪里、循环几次”的流程。鱼点也不再在规划配置里逐项写死：
`forest_city.fishing_spot` 与 `menethil.fishing_spot` 锚点在世界模型中声明
`tags: [fishing_spot]`，`fishing_cast_once` 只需要求 `requires.position.any_tag: fishing_spot`。
以后新增可钓鱼点时，在对应场景锚点上补同一个标签并完善坐标/移动事实，规划器就会自动把它纳入候选。
系统在离线阶段读取
`war3.jiubing2.planning` 中的次数型目标、能力契约和世界模型事实，生成候选计划；
执行层认领并绑定窗口后逐步执行，每步前复核停止键、目标进度、位置、物品/冷却和状态可信度。
目标达成后剩余步骤不再执行；前置失效或结果不确定时暂停并提示需要重规划或人工处理。

当前垂直切片使用 `fishing_cast_once` 原子能力：一次抛竿、等待中钩、收竿并产生结构化结果。
移动步骤复用 `EntityRegistry` 导航事实；旅行物品使用前先检查背包记账、冷却和物品栏快捷键。
旧钓鱼入口保持独立可用，不受新入口影响。

多开时规划状态按 `target_player + 目标实例` 隔离；`fishing_planning.yaml` 默认声明米奈希尔卷轴、
森林入口卷轴和鱼竿的物品栏位置，实际账号差异仍应通过方案/补丁配置调整。

## 声望钓鱼（局内特殊）

- **类名**：`IngameSpecialTask`
- **源码**：`src/GameBot/runner/tasks/war3/jiubing2/festival/ingame_special.py`
- **配置**：`config/data/war3/jiubing2/tasks/festival/ingame_special.yaml`
- **运行命令**：`uv run python -m GameBot.runner.tasks.war3.jiubing2.festival.ingame_special ingame_special`
- **依赖**：`tasks.reputation.daily_reputation` + `tasks.others.fishing` + 三个钓鱼点所属场景闭包

### 功能

组合编排：每日声望（黑石城 + 森之城）→ 移动到所选钓鱼点 → 调用 `FishingTask` 钓鱼。
`orchestration.reputation.enabled` / `orchestration.fishing.enabled` 可分别开关声望与钓鱼阶段。

### 钓鱼点选择

`orchestration.fishing.selected` 在 `spots[]` 中三选一。每个 spot 只声明 `destination`；
移动路径不在任务配置里手写，而是由 `EntityRegistry` 的导航图自动搜索：
物品边（传送卷 `landing`）→ 场景内路线边（`edges.routes`）→ 传送边（`edges.teleport`）。

当前拓扑下推导出的路径为：

| key | 钓鱼点 destination | 自动推导路径 |
|-----|-------------------|--------------|
| `menethil` | `menethil.fishing_spot` | `menethil_scroll` → `menethil.resurrection_stone_to_fishing_spot` |
| `forest_city` | `forest_city.fishing_spot` | `forest_entrance_scroll` → `menethil.forest_entrance_to_forest_waygate` 路线 → `menethil.forest_waygate` 传送边 → `forest_city.menethil_waygate_to_fishing_spot` |

运行层在创建大漠客户端前会按当前背包旅行物品预检路径；配置闭包、路线/传送边
或旅行物品不满足时会直接报错终止，避免声望全部做完后才发现鱼点不可达。

### 起点约束

- 独立 `FishingTask` 不负责移动鱼点，仍需玩家提前把英雄移动到鱼点附近。
- `IngameSpecialTask` 不依赖声望结束时的位置：钓鱼阶段总会先从保守起点 `ingame.*`
  重新寻路并执行完整路径，通过对应传送卷轴把英雄重置到目标区域，再走路线/传送边到鱼点。
- 组合任务物品栏必须同时携带所选鱼点路径需要的传送卷轴与鱼竿。

### 关键配置

| 配置项 | 说明 |
|--------|------|
| `orchestration.fishing.selected` | 当前钓鱼点 key |
| `orchestration.fishing.spots[]` | 可选钓鱼点方案：`key/label/destination`（路径自动推导） |
| `tasks.others.fishing.loop.count` | 钓鱼阶段抛竿次数（绝对寻址覆盖钓鱼子任务） |

