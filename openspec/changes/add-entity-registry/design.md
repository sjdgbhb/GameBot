# Design: add-entity-registry

## Context

动机见 proposal.md。与设计相关的现状和约束：

- **配置按闭包加载**：`config.load_task(name)` 只合并该配置 extends 闭包内的文件。场景数据在
  `cfg["war3"]["jiubing2"]["scenes"][<场景id>]`，物品在 `cfg["war3"]["jiubing2"]["items"]`。
  钓鱼任务的闭包里没有任何场景，无尽闭包里只有米奈希尔/皇宫。业务代码和任务 `__init__`
  不允许自己 `load_task`（docs/modules/config.md 调用规范）。
- **合并语义**：`_deep_merge` 对 dict 递归合并、对 list 整体替换。以 id 为键的表（如
  `anchors.<id>`、`edges.teleport.<id>`）可被变体按字段覆盖；数组则只能整表重写。
- **物品 id 现状**：`derive.resolve_item_names` 在 `load_task` 和 exe 入口里把 `item = "名称"`
  解析成数字 `item_id`；`combat_helper.get_inventory_hotkey(s)(hero_cfg, item_id:int)` 按数字匹配。
  web 前端（`InventoryGrid.vue`、`stores/hero.ts`）和 `user_configs.json` 存数字 `item_id`，
  `-1` 表示空格。用户已确认：保留数字 id，另加字符串 `key`。
- **写死的物品 id**：`fishing.py:45`(7)、`scene_navigator.py:54/71/96`(4/5/4)、
  `patrol_loot.py:122`(9)、`patrol_loot.py:459`(0)、`wind_dragon.py:421`(9，`paladin_wind_dragon`
  继承该逻辑，自身无写死 id)、`combat_helper.py:164`(9)、`endless_runner.py:256`(8)。
- **移动原语**：`InputController.move_to_minimap_point(mini, coords, mode, time)` 和
  `go_through_teleport(tp)` 已经存在；NPC 走位的写法统一是 `coords + walk_offset`。
  `move_to_minimap_point` 是"点小地图切视角 → 点目标"，属于**场景内绝对定位**，与英雄当前站位无关。
- **lint**：`python -m GameBot.config lint` 是通用结构校验，不懂九种兵器2 的领域数据。

## Goals / Non-Goals

**Goals:**
- 一个纯数据、无 dm/pywin32 依赖、可单元测试的注册表模块，由已加载的 cfg 闭包构建
- 位置（状态）的写法、解析与"范围包含"判断在这里定死，变更 2/3 直接用
- `todo` 占位约定是通用配置约定（放在 config 层），注册表只是它的一个使用方

**Non-Goals:**
- 不执行积木、不跟踪冷却（变更 2）；不做编排静态检查（变更 3）。两者的约定只在文末记录
- 自动寻路当前只覆盖局内物品边、场景内路线边与显式 `to` 传送边；`reach` 枢纽边、
  复活石技能传送板和进出游戏会话边仍由专用流程执行
- 不处理技能命名（见文末"记录：技能命名"）
- 不改 web 前端，不迁移 `user_configs.json`

## Decisions

### D1. 物品：数字 `id` + 字符串 `key` + 显示名 `name`，`cd` 必填

```toml
items = [
  {id = 0, key = "pickup",                 name = "拾取",     cd = 0},
  {id = 4, key = "menethil_scroll",        name = "米奈希尔传送卷轴",
   cd = 30, landing = "menethil.resurrection_stone", aliases = ["米奈希尔传送券"], todo = ["cd"]},
  {id = 5, key = "forest_entrance_scroll", name = "远古森林外围入口传送卷轴",
   cd = 30, landing = "menethil.forest_entrance", todo = ["cd"]},
  {id = 7, key = "fishing_rod",            name = "鱼竿",     cd = 0},
  # ...
]
```

- 数字 id 继续作为持久化标识（web/user_configs/hero.inventory 的 `item_id`），零迁移；
  数字 id 不允许重新编号（存量 `user_configs.json` 依赖它）
- `key` 给代码和编排用；显示名只在这里出现；旧名进 `aliases`
- 完整 key 表：`pickup` 拾取、`hp_potion` 血瓶、`mp_potion` 蓝瓶、`invincible` 无敌、
  `menethil_scroll`、`forest_entrance_scroll`、`blink_dagger` 跳刀、`fishing_rod` 鱼竿、
  `crystal` 水晶、`pet_food` 宠物食物
- **`cd` 必填**（非负数）：不设缺省值，避免"忘了填"被变更 2 的冷却跟踪当成"不用等"
- 冷却取值：传送卷 30（约值，标 todo）；其余未实测的取 60（"所有物品冷却不超过 1 分钟"的上界，
  标 todo）；鱼竿 0（钓鱼自己控制节奏，**有意取值，不标 todo**）；拾取是格子动作，0，不标 todo
- 已知例外：前端 `stores/hero.ts` 按显示名 `'宠物食物'` 找宠物食物、`web/api/services.py` 默认物品栏
  按名称写传送卷。本次 `load_items` 增加返回 `key` 字段，前端改按 key 查找留待后续（不在本次范围）
- 备选：①改成字符串 id——要改前端和迁移 user_configs，用户已否决；②代码按显示名引用——
  改名会牵连代码，违背"显示名只定义一处"

### D2. `resolve_item_names` 识别 name / aliases / key

`derive.resolve_item_names` 建的查找表从 `{name: id}` 扩成 `{name|alias|key: id}`，其余行为不变
（已有 `item_id` 的条目不动；解析成功删 `item`；找不到只告警）。web `services._resolve_inventory_item_names`
改为调用同一个函数（传原始 items 表），避免两套解析逻辑分叉。冲突检查不放在这里——由 `ItemTable`
构建时负责（web 与 `load_task` 读同一张 items 表，集成测试对完整 items 表构建一次即可同时覆盖两条路径），
这里遇到重复名按"先到先得"处理，避免在配置加载路径上引入新的失败点。

### D3. 模块位置与构建方式：`ItemTable` + `EntityRegistry`

- 位置：`runner/business/war3/jiubing2/entity_registry.py`（九种兵器2 领域数据，和
  `scene_navigator` 同层；不放 `config/`，因为 config 引擎是通用的、不应知道九种兵器2）
- **`ItemTable.from_cfg(cfg)`**：只读 `war3.jiubing2.items`，校验 key 格式、cd、命名冲突；
  提供 `item(ref)`、`item_id(key)`、`item_by_id(id)`。只需要物品 id 的使用方（fishing、
  combat_helper 等）只构建它，不牵连场景/路线校验。items 表缺失或为空时抛错
- **`EntityRegistry.from_cfg(cfg)`**：组合 `ItemTable`，再加层级/场景/锚点/路线与物品 `landing` 解析；
  只读入参 cfg 闭包，不 `load_task`，构建失败抛 `EntityRegistryError`。需要场景/路线的使用方
  （本次只有 ingame_special）在 `__init__` 里构建一次并持有；构建开销很小，不做跨实例缓存
- 全量校验：`EntityRegistry.load_all()` 是工具入口（允许 `load_task`），逐个加载
  `war3.jiubing2.scenes.*`，**深拷贝后**合并（`load_task` 返回的是缓存对象，不能原地改）再构建并做严格校验；
  供集成测试和 `uv run python -m GameBot.runner.business.war3.jiubing2.entity_registry check` 使用
- 数据模型用 frozen dataclass：`Item`、`Layer`、`Scene`、`Anchor`、`State`、`Route`、`RoutePoint`

```
cfg 闭包 ──from_cfg──► EntityRegistry
  war3.jiubing2.items          ─► ItemTable（id/key/name/aliases 索引）
  war3.jiubing2.layers         ─► layers
  war3.jiubing2.scenes.<id>    ─► 场景（[this] 顶层字段）+ 锚点（[this.anchors.*]）
                                  + 边（[this.edges.teleport.*] / [this.edges.routes.*]）
```

### D4. 层级与场景声明

```toml
# jiubing2.toml —— 层级只有 id 与显示名，不挂锚点
[this.layers.kk_room]
name = "KK房间"

[this.layers.ingame]
name = "局内"

# scenes/forest_city.toml —— 文件即场景：声明/锚点/边三段
[this]
name = "森之城"
layer = "ingame"

[this.anchors]
diana = {name = "狄安娜", mini_coords = [230,986], coords = [936,432]}   # 锚点即实体记录
fishing_spot = {name = "鱼点", desc = "森之城钓鱼点"}

# scenes/tavern.toml（新增，只含场景声明+锚点）
[this]
name = "酒馆"
layer = "ingame"

[this.anchors]
spawn = {name = "出生点"}
```

- 场景 id = 文件名（即 cfg 里 `scenes` 下的键），不另写 id，避免两处不一致
- **场景文件五段式**：`extends`/`requires`（依赖）→ `[this]` 顶层字段（场景声明 name/layer）
  → `[this.anchors.*]`（锚点 = 实体记录：位置数据 + 交互数据一体，任务格/board/skill 等随条目）
  → `[this.edges.teleport.*]` / `[this.edges.routes.*]`（两类边：传送 / 场景内路线，
  路线 from 可为 `场景.*` 表示接近走段）。NPC 不设单独 `npcs` 表，
  `resurrection_stone.point/skill`、`endless_npc.point/skill` 均并入对应锚点
- **锚点只属于场景**，层级不挂锚点（出生点属于酒馆场景）
- 层级 id 和场景 id 共用一个"区域"命名空间，不得同名
- 本次注册的场景和公共锚点：

| 场景 id | 显示名 | 锚点 |
|---|---|---|
| tavern | 酒馆 | `spawn` 出生点（新增场景文件） |
| menethil | 米奈希尔 | `resurrection_stone` 复活石（含 `skill` 技能格）、`forest_entrance` 森林入口、`forest_waygate`/`palace_waygate` 传送圈 |
| blackstone_city | 黑石城 | `guard_captain` 守卫队长、`stigmata` 圣痕（含 `board`） |
| forest_city | 森之城 | `diana` 狄安娜（含 `beast_grid`）、`fishing_spot` 鱼点、`menethil_waygate` 传送圈 |
| palace | 皇宫 | `menethil_waygate` 米奈希尔传送圈（皇宫侧回城圈）、`endless_npc` 无尽入口NPC（含 `skill`） |
| kami_village | 卡米村 | `jephite` 杰菲特（含任务格） |
| wind_dragon | 风龙 | `wind_dragon` 风龙裂隙（含 `boss_rift_coords`） |

- 备选：在 jiubing2.toml 集中声明所有场景——但闭包外的场景数据本来就不会加载，集中声明会
  出现"注册了却没数据"的场景；放在各自场景文件里，场景在不在闭包内就是一件事

### D5. 状态（位置）：写法、解析与范围包含

状态只表示**位置**，写法统一为点分两段 `区域.锚点`，与现有 `teleport = "menethil.forest_waygate"`、
`npc = "forest_city.diana"` 的"所属.成员"引用方向一致。场景 id 全局唯一、锚点在场景内唯一，
两段即可唯一定位，不引入多级归属链（区域间的包含关系由场景的 `layer` 属性表达，与命名无关；
以后需要更细的包含关系可给场景加 `parent` 字段，写法不变）。

`State(kind, area, anchor)`，三类：

| kind | 写法 | 含义 |
|---|---|---|
| `anchor` | `forest_city.diana` / `森之城.狄安娜` | 具体位置 |
| `region` | `forest_city.*` / `局内.*` | 区域内任意位置（作结束位置时表示"在区域内、具体位置不确定"） |
| `bare` | `KK房间` | 没有场景的层级本身 |

解析规则（每段依次按 id → 显示名 → 别名查找）：
- 一段：必须是**没有场景**的层级 → `bare`；若是有场景的层级（如 `局内`）报错提示写 `局内.*`；
  若是场景（如 `森之城`）报错提示写 `森之城.*` 或 `森之城.<锚点>`
- 两段：第一段为场景或层级；第二段为 `*` → `region`；否则为锚点 → `anchor`，此时第一段必须是场景
  （层级不挂锚点，报错提示写 `<场景>.<锚点>` 或 `<层级>.*`）。没有场景的层级不接受 `.*`
  （提示直接写层级名）
- 三段及以上：报错
- 保留字 `*`；所有 id 为 ASCII 小写下划线（`^[a-z][a-z0-9_]*$`）；显示名与别名不得含 `.`、`*`、空白

范围包含 `covers(required, provided) -> bool`：判断"上一步结束时的位置 provided 是否落在
下一步要求的范围 required 内"。记 `s ∈ X` 为"场景 s 属于区域 X"（`X == s` 或 `X == layer(s)`），
`R ⊆ X` 为"区域 R 包含于区域 X"（`R == X`，或 R 是场景且 `layer(R) == X`）：

| required \ provided | 具体 `s.a` | 区域 `R.*` | 层级 `L` |
|---|---|---|---|
| 具体 `t.b` | `s.a == t.b` | 否 | 否 |
| 区域 `X.*` | `s ∈ X` | `R ⊆ X` | 否 |
| 层级 `M` | 否 | 否 | `L == M` |

- `display(state)` 给显示形式、`str(state)` 给 id 形式；`State` 可哈希，可作字典键
- 不设"未知"类：原先的"未知@X"即作结束位置时的 `X.*`

### D6. 路线：以 id 为键的表

```toml
# scenes/forest_city.toml
[this.routes.fishing_spot]
from = "forest_city.*"            # 小地图绝对定位，场景内任意位置可走
to = "forest_city.fishing_spot"
points = [
  {mini_coords = [138,961], coords = [945,462], walk_mode = 2, time = 15},
]

# scenes/menethil.toml
[this.routes.forest_city_diana]
from = "menethil.forest_entrance"
to = "forest_city.diana"
points = [
  {teleport = "menethil.forest_waygate"},
  {npc = "forest_city.diana"},
]
```

- **写法**：`[this.edges.routes.<id>]`，与 `anchors.<id>`/`edges.teleport.<id>` 一致；变体可用
  绝对寻址 `[war3.jiubing2.scenes.forest_city.edges.routes.fishing_spot]` 按字段覆盖单条路线
- **引用**：`<场景id>.<路线id>`（如 `forest_city.fishing_spot`）。路线只出现在 `route(...)` 查询与
  执行处；状态只出现在 `from`/`to`/`landing`/requires/ensures 中，二者字段不同，同名不冲突
- **命名**：路线 id = 终点；终点在本场景时写锚点 id（`fishing_spot`），跨场景时写 `<场景>_<锚点>`
  （`forest_city_diana`、`palace_entrance`），避免 `menethil.diana` 被读成"米奈希尔的狄安娜"。
  同一场景内到同一终点有多条路线时，后缀 `_from_<起点锚点>`
- **声明位置**：路线写在 `from` 所属场景的文件里；`from` 为本场景的具体锚点或本场景区域 `<场景>.*`；
  `to` 必须是具体锚点
- **点类型**（恰好一种）：普通走点（`mini_coords`/`coords`/`walk_mode`/`time` 必须写全）、
  `teleport = "<场景>.<传送条目>"`（被引用条目须含 `mini_coords`/`coords`/`walk_mode`/`time`/`trigger`）、
  `npc = "<场景>.<npc键>"`（被引用 NPC 须含 `mini_coords`/`coords`/`walk_mode`/`time`，`walk_offset` 可选，缺省无偏移）。
  字段不全在构建时报错，执行时不补默认值
- 构建时把点解析成可执行形式：`RoutePoint(kind="walk"|"teleport", data=dict, source=点路径)`；
  `npc` 点 → walk（`coords + walk_offset`）；`teleport` 点 → teleport（带传送条目全部字段）
- 跨场景引用：被引用场景不在闭包时，路线标记 `unavailable_reason`，`route(ref)` 报错；
  被引用场景在闭包内但条目写错 → 立即报错。是否"场景根本不存在"只能由全量校验判断
- `routes_from(state)`：返回 `covers(route.from, state)` 为真的路线（`from = forest_city.*` 的路线
  对森之城任意具体位置都可用）
- 本次路线（不新增占位路线）：

| 引用 | from → to | 点 |
|---|---|---|
| `forest_city.fishing_spot` | 森之城.* → 森之城.鱼点 | 原 `ingame_special.fishing_spot` 走点（坐标经确认为实测有效，不标 todo） |
| `menethil.forest_city_diana` | 米奈希尔.森林入口 → 森之城.狄安娜 | forest_waygate 传送 → 狄安娜 NPC 点 |
| `menethil.palace_entrance` | 米奈希尔.落点 → 皇宫.入口 | palace_waygate 传送 |

- 备选：①`[[this.routes]]` 数组——变体调一条路线须整表重写，否决；②只支持走点和传送圈两类——
  `forest_city_diana` 的最后一步就是"走到狄安娜"，不支持 `npc` 点就得复制坐标，同一数据两处维护
- 已知局限：路线只表达"走/传送"，不表达"按 F1 居中"等非移动步骤，所以 `menethil.palace_entrance`
  与 `SceneNavigator.enter_palace`（过圈前 `center_hero`）并不等价；本次不执行该路线，变更 2 再扩展

### D7. 执行路线：`InputController.walk_points`

ingame_special 需要真正执行 `forest_city.fishing_spot`。因为注册表已经把点解析成 walk/teleport
两类通用移动，执行器不需要懂九种兵器2 的概念，放在 `InputController`（war3 通用层）：

```python
def walk_points(self, points, stop_event=None):
    for p in points:  # RoutePoint
        if p.kind == "teleport":
            self.go_through_teleport(p.data, stop_event)
        else:
            self.move_to_minimap_point(
                p.data["mini_coords"], p.data["coords"], p.data["walk_mode"], p.data["time"], stop_event
            )
```

- 不补默认值：字段完整性已由注册表构建时保证
- 不在开头自动按 F1：迁移前 `_walk_to_fishing_spot` 没按，保持行为一致；要不要先选中英雄由
  变更 2 的步行积木决定
- **bind_window 边界**：`walk_points` 自己不绑定窗口，必须在调用方已有的
  `with self.dm.bind_window(hwnd, ...)` 内调用；ingame_special 沿用原来"先 `set_client_size`
  → 再 bind → 执行"的顺序，只是把里面的一次 `move_to_minimap_point` 换成 `walk_points`
- **注册表构建时机**：ingame_special 在 `__init__` 构建 `EntityRegistry` 并取出路线，配置错误或
  路线不可用在声望流程开始前就报错终止（不再有"未配置鱼点则原地钓鱼"的兜底——鱼点路线在场景配置里，
  变体无法删除，缺失只可能是配置错误）
- **force_refresh_layered**：只操作 war3 窗口（非 layered），不涉及 KK 窗口，不需要刷新
- **跨环境边界**：注册表与解析在主环境进程内完成；输入仍经现有 `DmClient` 走 dm_bridge 子进程，
  调用链没有变化：

```
主环境 (.venv, 3.12)                              dm_bridge 子进程 (.venv-dm, 3.8 x86)
IngameSpecialTask
  └ EntityRegistry.route("forest_city.fishing_spot")   （纯数据，进程内）
  └ with dm.bind_window(hwnd):
       war3.walk_points(points) ── DmClient RPC ──► 大漠 COM MoveTo/LeftClick/KeyPress
```

### D8. `todo` 占位约定（config 层通用）

- `todo = true`：整条是占位；`todo = ["字段", ...]`：列出的字段是占位；其他值（如 `false`）视为无占位
- `derive.collect_todos(node, prefix="") -> list[TodoEntry(path, fields)]`：递归遍历 dict/list，
  `fields=None` 表示整条；放在 config 层是因为它不依赖领域知识
- 列表元素路径：元素是含 `key` 的表时用 `[<key>]`，否则含 `id` 时用 `[<id>]`，都没有才用下标 `[<n>]`
  （如 `war3.jiubing2.items[menethil_scroll]`），避免表调整顺序后路径漂移
- 注册表：`item_todos(key)`、`route_todos(ref)`（路线本身 + 各点 + 被引用的传送条目/NPC 条目）
- 注册表只列出占位、不拦截使用；是否因占位拒绝启动由变更 3 决定
- CLI：`python -m GameBot.config todos <配置名>`，跳过 `_extends`，逐行打印 `点路径  [字段...]|<整条>`，
  末尾汇总；只列出，不报错，退出码 0
- 消费方不认识 `todo` 也没问题：现有代码都是按键取值，多一个键不影响

### D9. 写死物品 id 的替换

各调用点在构造时 `self._items = ItemTable.from_cfg(cfg)`（或只取 `item_id(key)` 的结果缓存在实例上），
例如 `fishing.py`：`get_inventory_hotkey(self.hero_cfg, items.item_id("fishing_rod"))`。
`get_inventory_hotkey(s)` 签名不变。日志里的"物品 id=9"改成显示名。`combat_helper._item_names`
改用 `ItemTable.item_by_id(id).name`。现有单测里 `CombatHelper` 等用不含 items 的 cfg 构造，
需在 fixture 中补 `war3.jiubing2.items`。

## Risks / Trade-offs

- [注册表构建会让任务因为闭包里某个场景写错而启动失败] → fail-fast 是预期；只需物品的使用方走
  `ItemTable` 不受场景影响；增加全量校验的集成测试，配置写错在 CI/本地 pytest 就会暴露
- [跨场景引用延迟校验，单个任务闭包发现不了"场景名拼错"] → 全量校验入口 + 集成测试兜底
- [`resolve_item_names` 遇到重复名"先到先得"，可能静默选错] → `ItemTable` 构建对重复名报错，
  集成测试对完整 items 表构建一次即可拦住（web 与 load_task 共用同一张表）
- [占位的 cd 值（60/30）不准] → 都标了 todo，`todos` CLI 可列出清单
- [变体覆盖路线要写较长的绝对寻址段] → 换来按字段覆盖；docs/modules/config.md 给出示例

## Migration Plan

1. 先加 config 层（`collect_todos`、`resolve_item_names` 扩展、`todos` CLI）和注册表模块及单测
2. 再改 TOML（items 补 key/cd/landing/aliases，layers，新增 tavern.toml，各场景 `[this]`/`[this.anchors]`/`[this.edges.*]` 五段式，
   路线），跑全量校验
3. 替换写死 id 的调用点（同步更新单测 fixture）；迁移 ingame_special 的 fishing_spot
4. 回滚：`git revert` 本变更的提交即可；数据迁移只有 `fishing_spot` 一处删除，
   其余都是加字段/加文件，旧代码读到多出来的键不受影响

## Open Questions

- 各物品真实冷却：需要实机测量后去掉 `todo`（不影响本设计）
- `menethil.forest_entrance` 是否真属于米奈希尔：forest_waygate 小地图坐标 x=161，与皇宫入口/复活石
  （x≈290）相距较远，可能是独立区域。归属影响 `menethil.*` 的范围判断，需实机确认；改归属只动 TOML
- `tavern.spawn` 的具体描述（desc）：等变更 3 的"开局"积木实测后补

## 记录：变更 2/3 的约定（本次不实现）

- **requires/ensures 只表示位置**，取值即本变更的状态三类；相邻积木衔接判断为
  `covers(next.requires, prev.ensures)`
- 其他前置条件不进 requires/ensures：携带物品用积木的 `uses_items = ["<物品key>", ...]`，启动前对照
  `hero.inventory` 静态校验；物品冷却由执行器运行时等待；局内阶段（读档、圣痕、卡牌）归入"开局"积木的职责，
  由其 ensures `tavern.spawn` 隐含
- 不写 ensures 表示位置不变（钓鱼、声望等原地完成的积木）；requires 可写列表，表示任一位置可启动
- 积木命名：id 用 ASCII 动宾短语（`use_menethil_scroll`、`enter_game`），已有任务沿用任务名；
  中文显示名 + `aliases`，与本变更的命名规则一致
- 编排只写积木与目标位置；跨场景移动由"物品落点 + 场景内路线 + 传送边"导航图自动补移动，
  路线不直接出现在编排里，也不维护任务内联 steps

## 记录：技能命名（本次不处理）

技能在 `hero.skills`、各任务 TOML 的 `type="skill"` 动作、`skill_controller` 等处按名称/键引用，
改名会牵连多处，和物品是同一类问题。后续可以用同样的"稳定 key + 显示名 + aliases"方案处理，
本次不动。

## 修订：路线/锚点模型（积木编排设计讨论后补充，见 tasks.md 第 7 组）

与"积木 + 编排"变更（`add-block-orchestration`）的设计讨论推翻了 D6 路线的部分约定。
D6 保留早期推演背景；凡与本节冲突的表述（跨场景路线、点级 time/walk_mode、编排拼接 steps、
`menethil.landing`/`palace.entrance` 命名等）均以本节为准：

- **路线收回场景内**：`to` 强制为本场景具体锚点；`from` 可为本场景具体锚点，也可为
  `<本场景>.*`（仅表示"场景内任意位置 → 锚点"的接近走段）。路线按声明方向执行，
  `points` 顺序本身就是移动脚本，不默认可逆；跨场景移动由物品边/场景内路线边/传送边
  组成的导航图自动寻路拼接，废止 `menethil.routes.forest_city_diana` 式胖路线、
  跨场景命名规则与任务内联 steps
- **传送边**：传送圈大多双向。**圈即锚点**——`edges.teleport.<id>` 条目写边字段（`trigger`/
  `walk_mode`/`time`/`to`/`desc`，`to = "目的场景.<对侧的圈>"`），圈的位置在同键 `anchors.<id>`
  上（传送点解析时自动合并）；两个方向的圈互指（menethil.forest_waygate ↔
  forest_city.menethil_waygate）；导航边起点为同键圈锚点（必须先走路线到圈，
  不是所在场景 `.*` 隐式可触发）；命名按目的地 `*_waygate`；落点位置≈圈位（实测有偏移再调）
- **接近走段**：`walk_mode`/`time` 是边属性（怎么走/走多久），不属于锚点（位置）。
  "场景.* → 锚点"接近走段 = `from` 为区域起点的路线（`edges.routes.<id>`，
  `from = "<场景>.*"`）；只承载业务导航接近（复活石落地、皇宫入口→无尽NPC）；
  任务积木内部的接/交走段写任务自身配置（`npc_walk_*`/`points`），不在场景文件重复。
  消费方经 `scene_anchor_view` 取"锚点位置 + 接近路线参数"合并视图；
  路线 `npc` 点走法/耗时取路线级值
- **会话边**：层间单向边写在 jiubing2 `[this.edges.session.*]`（显式 `from`/`to`，
  可为裸层级/区域/锚点）：`enter_game`（kk_room → 酒馆出生点，执行含读图+选英雄——
  读档/圣痕/卡片/技能选择是边的执行内容，不是位置节点）、`leave_game`（ingame.* →
  kk_room）；单边即单向
- **物品边**：物品 `landing` 即导航图中的物品边 `ingame.* → landing`，代价为 `delay`，
  不建显式路线（D6 备选方案已定）；执行侧只把背包中可解析快捷键的旅行物品放入 `allowed_items`
- **导航图寻路**：`EntityRegistry.find_path` 统一搜索物品边、路线边、显式 `to` 传送边；
  代价第一排序为总耗时，第二排序为边数。目的地可为区域（到达其覆盖的任意状态即成功）；
  `reach` 只是枢纽能力声明，没有具体落点，不进可执行寻路图。`SceneNavigator.travel_to`
  对未绑定调用方自准备/绑定窗口；已绑定流程（如无尽进皇宫）调用
  `travel_to_in_current_binding` 复用同一寻路结果直接执行，不嵌套绑定
- **路线字段**：`time`/`walk_mode` 上移到路线级；`points` 改为可选（缺省 = 用 `to` 锚点
  的接近数据直接走）；锚点上的 `walk_mode`/`time` 为过渡字段（过渡期保留可读，
  消费方改造在 add-block-orchestration 的积木化任务中完成）
- **锚点即实体记录、统一列出**：场景全部锚点在 `[this.anchors]` 一处可见，每条目
  位置数据（`name`/`desc`/接近坐标 `mini_coords`/`coords`/`walk_offset`）与交互数据（任务格
  `*_grid`、`board`/`skill` 子表、`boss_rift_coords` 等）一体，注册表不校验交互字段；
  场景文件只剩 依赖 / `[this]` 声明 / `[this.anchors.*]` / `[this.edges.teleport.*]` /
  `[this.edges.routes.*]` 五段式（原 npcs 表、resurrection_stone.point/skill、
  endless_npc.point/skill 均并入锚点）；
  与同键 `edges.teleport.<id>` 条目关联（圈即锚点，`name`/`desc`/坐标缺省继承条目，两边写必须
  一致否则构建报错）；未在 `anchors` 列出的 teleport 条目不作锚点
- **锚点判据**：被 `from`/`to`/`requires`/`results`/`landing`/系统位置引用的才注册；
  `blackstone_city` 补 `stigmata` 锚点（原"私有位置不注册"判断作废）
- **改名**：`menethil.landing` → `menethil.resurrection_stone`（复活石附近；
  物品表 landing 引用同步）
- **数据增量**：`forest_city` 加 `[this.edges.teleport.menethil_waygate]`（森之城传送圈，
  trigger=walk，mini_coords=[260,993] coords=[1326,280] 用户实测，
  `to = "menethil.forest_waygate"`）；`menethil.forest_waygate` 加
  `to = "forest_city.menethil_waygate"`；新增 `forest_city.routes.diana`
  （from=menethil_waygate, to=diana, time=5, walk_mode=2, 无 points）；
  `palace_waygate` 加 `to = "palace.menethil_waygate"`，`menethil.routes.palace_entrance`
  重切或删除
- **米奈希尔两片区域**：复活石主城区与远古森林外围同属 menethil 场景但相距很远，
  游戏内实际靠传送卷衔接；`menethil.*` 边全域可用、耗时选路自动倾向卷轴
- **层级命名定稿**：`ingame` 不改 `war3`（war3 程序含读图/结算等非局内状态）
