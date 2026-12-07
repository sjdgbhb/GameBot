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

自动抛竿钓鱼：填充条循环稳定（实测 ~3.1s），用红色三角形出现时刻加周期
推算下次中钩时刻，提前 `retract_lead_time` 秒预判收竿，补偿按键到游戏执行
的固有延迟（约 100~200ms）。周期跨竿缓存：首竿等 2 次红色出现实测周期，
后续竿只等 1 次即可出手。

## 流程

1. 绑定窗口（`bind_mode` 默认后台），设置客户端尺寸
2. 循环抛竿：
   - F1×2 居中视角 → 移动到 `hook_coords` → 按物品栏快捷键（鱼竿）→ 左键点击
   - 轮询检测中钩：`mode=0` 找色（红色 `ff0000`），`mode=1` 先找图再找色兜底
   - 预判收竿（按实测填充周期提前按键）
   - OCR `prompt_text.last_area_coords` 区域检测成功文本（去重计数）
   - 每次收竿后按 `clear_nearby_probability` 概率发送清屏指令
3. 达到 `loop.count` 抛竿次数后停止

## 关键配置

| 配置项 | 说明 |
|--------|------|
| `mode` | 中钩检测方式：0 = 找色，1 = 找图（未命中找色兜底） |
| `loop.count` | 最大抛竿次数 |
| `loop.interval` | 每次钓鱼间隔（秒） |
| `hook_coords` | 抛竿点击坐标 |
| `is_test_check` | 测试模式：抛竿后框选检测区域，用于校准 `status_area_coords` |
| `clear_nearby_probability` | 每次收竿后清理附近物品的概率（0~1） |
| `check.status_area_coords` | 中钩检测区域 |
| `check.hook_color` / `check.hook_delta_color` | 找色颜色与每通道容差 |
| `check.hook_status_image` / `check.hook_sim` | 找图模板与相似度 |
| `check.retract_lead_time` | 预判收竿提前量（秒），偏晚调大、过早调小 |
| `check.hook_timeout` / `check.hook_check_interval` | 中钩等待超时 / 轮询间隔 |

> 钓鱼快捷键不写配置：由 `hero.inventory` 中鱼竿所在格子经 `inventory_slots`
> 映射得到。

## 停止条件

- 达到 `loop.count` 抛竿次数
- 收到停止信号（小键盘减号 / 浮窗 ✕ 按钮）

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
| `kami_village` | `kami_village.fishing_spot` | `kami_village_scroll` → `kami_village.kami_landing_to_fishing_spot` |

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

