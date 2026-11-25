# Proposal: add-entity-registry（实体注册表）

> 积木化任务编排三连变更的第 1 个：add-entity-registry → add-block-protocol → add-pipeline-orchestrator。

## Why

后续的"积木 + 编排"要靠位置状态来衔接积木（上一块结束时的位置要落在下一块要求的范围内），
但现在仓库里没有一份统一、可被程序查询的实体数据：物品在代码里写死数字 id（`fishing.py` 的 7、
`scene_navigator.py` 的 4/5、`patrol_loot`/`wind_dragon`/`combat_helper` 的 9/0、`endless_runner` 的 8），
场景没有显示名和层级，路线散在各任务 TOML 里（如 `ingame_special.fishing_spot`），未实测的数据
只靠 `# TODO` 注释，程序识别不出来。先把实体注册表立起来，变更 2/3 才有可靠的名字、位置和路线可用。

## What Changes

- **物品表扩展**（`war3/jiubing2/jiubing2.toml` 的 `items`，仍是唯一来源）：
  - 保留数字 `id`（web 前端、`user_configs.json` 继续使用，不迁移、不重新编号）
  - 新增稳定字符串 `key`（如 `menethil_scroll`），供代码与编排引用
  - 新增必填 `cd`（冷却秒数，无缺省值）、`landing`（落点位置，只有传送卷有）、`aliases`（旧名/别名）
  - 未实测的冷却用 `todo` 占位标记；鱼竿、拾取的 `cd = 0` 是有意取值，不标 todo
- **去掉代码里写死的物品 id**：`fishing.py`、`scene_navigator.py`、`patrol_loot.py`、
  `wind_dragon.py`、`combat_helper.py`、`endless_runner.py` 改为通过轻量物品表 `ItemTable` 按 `key`
  查 id（不牵连场景/路线校验）；`get_inventory_hotkey(s)` 的签名不变
- **层级与场景注册**：
  - `jiubing2.toml` 声明层级：`kk_room`（KK房间）、`ingame`（局内）；层级不挂锚点
  - 每个 `scenes/*.toml` 新增 `[this.scene]`：显示名、所属层级、公共锚点
    （与 `npcs` 同键时沿用该 NPC 的 desc）、别名
  - 新增 `scenes/tavern.toml`（酒馆），注册出生点锚点 `spawn`
- **位置状态模型**：写法统一为点分两段，与现有 `teleport = "menethil.forest_waygate"` 引用方向一致——
  具体位置 `forest_city.diana` / `森之城.狄安娜`、区域 `forest_city.*` / `局内.*`、无场景层级 `KK房间`；
  每段同时接受 id、显示名、别名；提供范围包含判断 `covers(required, provided)`，供变更 2/3 判断
  相邻积木能否衔接
- **路线**：场景 TOML 新增以 id 为键的表 `[this.routes.<id>]`（`from`/`to`/`points`），以
  `<场景>.<路线id>` 引用，变体可按字段覆盖单条路线；`from` 可写本场景区域（小地图移动与站位无关）；
  `points` 支持普通走点、传送圈（引用 `teleport.*` 条目）、NPC 引用（复用 `npcs.*` 点位），字段须写全
  - 迁入：`ingame_special.fishing_spot` → 路线 `forest_city.fishing_spot`（`forest_city.*` → 鱼点）
  - 新增：`menethil.forest_city_diana`（森林入口 → 狄安娜）、`menethil.palace_entrance`（落点 → 皇宫入口）
  - **BREAKING**（仅配置层）：`ingame_special.toml` 删除 `[this.fishing_spot]`，`ingame_special.py`
    改为执行路线；现有变体都没有覆盖该段
- **占位约定**：`todo = true`（整条是占位）或 `todo = ["字段", ...]`（指定字段是占位），
  程序能识别；新增 `python -m GameBot.config todos <配置名>` 列出闭包里的全部占位
  - 只有本次新增的估计值标 `todo`；现有 `# TODO` 注释保持原样，不转换；不新增占位路线
- **命名**：每个实体都有"稳定 id（ASCII 小写下划线）+ 显示名"，显示名只定义一处、不得含 `.`/`*`/空白；
  旧名放进 `aliases`；名字在各自命名空间内必须唯一，构建时检查
- **不在本次范围**：技能命名的改名牵连问题；积木、编排、冷却跟踪（变更 2/3，约定只在 design 里记录）；
  前端改按物品 key 查找（本次只在 `load_items` 返回中新增 `key`）

## Capabilities

### New Capabilities
- `entity-registry`：九种兵器2 地图实体注册表——物品（数字 id + 稳定 key + 显示名 + cd/落点/别名）、
  层级/场景/锚点、位置状态解析与范围包含、场景路线、`todo` 占位约定及查询

### Modified Capabilities
（无。现有 `claim-registry`、`window-claim` 的需求不变）

## Impact

- **环境**：只影响主环境 `.venv`（Python 3.12）；不碰 `.venv-dm`/dm_bridge，不新增依赖
- **输入/截图约束**：注册表是纯数据模块，不做输入注入也不截图；`ingame_special` 改为执行路线后
  仍在原来的 `bind_window` 上下文里调用现有的 `move_to_minimap_point`/`go_through_teleport`，
  不涉及"双环境隔离"和"禁止 dx 截图"约束
- **配置**：`jiubing2.toml`（items、layers）、`scenes/*.toml`（scene、routes）、新增 `scenes/tavern.toml`、
  `tasks/festival/ingame_special.toml`（删除 fishing_spot）
- **代码**：新增 `runner/business/war3/jiubing2/entity_registry.py`（`ItemTable`、`EntityRegistry`）；
  `config/system/derive.py`（占位收集，`resolve_item_names` 同时识别 key/别名）；`config/__main__.py`
  （`todos` 子命令）；上面列出的写死 id 的调用点；`war3/input_controller.py`（`walk_points`）；
  `ingame_special.py`；`web/api/services.py`（物品名解析识别别名，`load_items` 新增 `key`，接口格式兼容）
- **测试**：现有单测中用不含 items 的 cfg 构造 `CombatHelper` 等的 fixture 需补 items
- **兼容性**：数字 `item_id`、web 接口、`user_configs.json`、exe 用户配置（按物品名写）全部不变
- **已知例外**：前端 `stores/hero.ts` 按显示名找宠物食物，改物品显示名时须同步（后续改按 key）
- **文档**：`docs/modules/config.md`（占位约定、items 字段、路线覆盖示例）、`AGENTS.md`（物品引用规范一行）
- **回滚**：都是加法改动加一次数据迁移，回滚就是 `git revert` 本变更的提交；
  `fishing_spot` 迁移可以单独回退（把 `[this.fishing_spot]` 段和 `_walk_to_fishing_spot` 恢复回来）
