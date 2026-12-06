# Tasks

## 1. config 层：占位约定与物品名解析

- [x] 1.1 在 `config/system/derive.py` 新增 `collect_todos(node, prefix="")`（识别 `todo = true` / `todo = [字段...]`，递归 dict/list，列表元素路径优先用 `[key]`、其次 `[id]`、最后下标，返回点路径 + 字段），并从 `config/system/__init__.py`、`config/__init__.py` 导出；新增 `tests/unit/test_config_todos.py` 覆盖整条占位、字段占位、`todo = false`、列表内内联表（含按 key / id / 下标三种路径），`uv run pytest tests/unit/test_config_todos.py` 通过
- [x] 1.2 扩展 `derive.resolve_item_names`：查找表同时收录 `name`、`aliases`、`key`（重复名先到先得），其余行为不变；补单测（别名→id、key→id、未知名只告警且保留 `item`、已有 `item_id` 不动），`uv run pytest tests/unit -k resolve_item` 通过
- [x] 1.3 `config/__main__.py` 新增 `todos <配置名>` 子命令（跳过 `_extends`，逐行打印点路径与字段，末尾汇总；无占位输出"无占位"；退出码 0）；验证：`uv run python -m GameBot.config todos kk` 输出"无占位"并以 0 退出
- [x] 1.4 `web/api/services.py` 的 `_resolve_inventory_item_names` 改为调用 `derive.resolve_item_names`（传 jiubing2.toml 原始 items），`load_items` 返回字段保持 `id`/`name` 并新增 `key`；`uv run pytest tests/unit/test_services.py tests/unit/test_services_edge.py tests/unit/test_web_api.py` 通过

## 2. 注册表模块

- [x] 2.1 新建 `runner/business/war3/jiubing2/entity_registry.py`：frozen dataclass `Item`/`Layer`/`Scene`/`Anchor`/`State`/`RoutePoint`/`Route` 与 `EntityRegistryError`，模块不导入 dm/pywin32；并在 `jiubing2/__init__.py` 的惰性导出中登记 `ItemTable`、`EntityRegistry`；验证：`uv run python -c "from GameBot.runner.business.war3.jiubing2.entity_registry import ItemTable, EntityRegistry"` 成功
- [x] 2.2 实现 `ItemTable.from_cfg`：读 `war3.jiubing2.items`（缺失/为空报错），校验 key 格式、`cd` 必填且非负、id/key/name/alias 互不冲突、显示名与别名不含 `.`/`*`/空白；提供 `item(ref)`（key/name/alias/数字 id）、`item_id(key)`、`item_by_id(id)`；新增 `tests/unit/test_entity_registry.py` 用内存 cfg 覆盖 spec「物品定义唯一来源」「物品引用解析」「命名唯一与别名」中的物品场景并通过
- [x] 2.3 实现 `EntityRegistry` 的层级与场景索引：组合 `ItemTable`，读 `war3.jiubing2.layers` 与各 `scenes.<id>.scene`，校验 layer 存在、层级不挂锚点、层级与场景不同名、锚点冲突、id 格式与显示名非法字符、保留字 `*`，NPC 同键锚点沿用 `npcs.<id>.desc`；补单测覆盖 spec「层级注册」「场景注册」场景（含闭包外场景用 id 引用时提示 `war3.jiubing2.scenes.<id>`）
- [x] 2.4 实现状态解析（两段写法、三类状态、段数与单段规则）、`display`/id 形式输出与 `covers(required, provided)`（按 design D5 规则表）；补单测覆盖 spec「状态解析与规范化」「状态范围包含」全部场景
- [x] 2.5 实现路线：读 `scenes.<id>.routes.<路线id>`，校验 `from` 为声明场景的锚点或区域、`to` 为具体位置、点类型恰好一种、走点/传送条目/NPC 所需字段齐全、`teleport`/`npc` 引用存在；`npc` 点叠加 `walk_offset`（缺省无偏移）解析为 walk 点，`teleport` 点带全部字段；闭包外场景引用标 unavailable，查询时报错；物品 `landing` 同样延迟校验；提供 `route(ref)`、`routes_from(state)`（按 `covers(route.from, state)`）；补单测覆盖 spec「场景路线」「跨场景引用按闭包延迟校验」场景（含变体按字段覆盖路线：内存 cfg 模拟合并后结果）
- [x] 2.6 实现 `item_todos(key)`、`route_todos(ref)`（路线 + 点 + 被引用的传送/NPC 条目，基于 `collect_todos`），查询路线不因占位报错；补单测覆盖 spec「占位数据标记」中物品与路线场景
- [x] 2.7 实现全量校验 `EntityRegistry.load_all()`（逐个 `load_task("war3.jiubing2.scenes.<id>")`，深拷贝后合并再严格校验，指向不存在场景的引用报错）及模块 `check` CLI；验证：`uv run python -m GameBot.runner.business.war3.jiubing2.entity_registry check` 在第 3 组数据落地后以 0 退出

## 3. TOML 数据

- [x] 3.1 `jiubing2.toml` 的 `items` 逐条补 `key`/`cd`，传送卷补 `landing`（`menethil.landing`、`menethil.forest_entrance`），`menethil_scroll` 补 `aliases = ["米奈希尔传送券"]`，估计的 cd 标 `todo = ["cd"]`，鱼竿/拾取 `cd = 0` 不标（取值按 design D1）；新增 `[this.layers.kk_room]`、`[this.layers.ingame]`（不挂锚点）；验证：`uv run python -m GameBot.config lint` 无错误
- [x] 3.2 新增 `scenes/tavern.toml`（`extends = ["war3.jiubing2"]`，只含 `[this.scene]`：酒馆、`ingame`、锚点 `spawn` 出生点）；六个已有 `scenes/*.toml` 新增 `[this.scene]`（name/layer/anchors，按 design D4 表）；验证：`uv run python -m GameBot.config lint` 无错误，`uv run python -m GameBot.config dump war3.jiubing2.scenes.forest_city` 可见 `scene` 节点
- [x] 3.3 `forest_city.toml` 新增 `[this.routes.fishing_spot]`（`from = "forest_city.*"`，点数据与 `# TODO` 注释原样从 `ingame_special.toml [this.fishing_spot]` 迁入，不标 todo）；`menethil.toml` 新增 `[this.routes.forest_city_diana]`、`[this.routes.palace_entrance]`；验证：2.7 的全量校验以 0 退出
- [x] 3.4 新增 `tests/integration/test_entity_registry.py`：调用 `load_all()` 全量校验通过；对完整 items 表构建 `ItemTable` 通过；断言 spec 中的示例（`menethil_scroll` 落点为 `menethil.landing`、`forest_city.fishing_spot` 点数据与原值一致、`routes_from(森之城.狄安娜)` 含 `forest_city.fishing_spot`、`routes_from(米奈希尔.落点)` 含 `menethil.palace_entrance`、`酒馆.出生点` 落在 `局内.*`）；`uv run pytest tests/integration/test_entity_registry.py` 通过
- [x] 3.5 验证 `uv run python -m GameBot.config todos war3.jiubing2.tasks.festival.ingame_special` 输出包含各物品 `cd` 占位（路径形如 `war3.jiubing2.items[menethil_scroll]`）且不含 `fishing_rod`/`pickup`，以 0 退出

## 4. 去掉写死的物品 id

- [x] 4.1 `fishing.py`（7→`fishing_rod`）、`scene_navigator.py`（4→`menethil_scroll`，5→`forest_entrance_scroll`）改为构造时用 `ItemTable` 取 id；更新相关单测 fixture 补 `war3.jiubing2.items`；`uv run pytest tests/unit` 通过
- [x] 4.2 `patrol_loot.py`（122 行 9→`pet_food`，459 行 0→`pickup`）、`wind_dragon.py`（421 行 9→`pet_food`，`paladin_wind_dragon` 继承无需改）改用 `ItemTable`，日志中的"物品 id=9"改为显示名；`uv run pytest tests/unit` 通过
- [x] 4.3 `combat_helper.py`（喂宠物 9→`pet_food`；`_item_names` 改用 `item_by_id`）、`endless_runner.py`（8→`crystal`）改用 `ItemTable`；`tests/unit/test_business.py` 中 `TestCombatHelperFeedPet` 等 fixture 的 cfg 补 `war3.jiubing2.items`；`uv run pytest tests/unit/test_runner_business.py tests/unit/test_business.py` 通过
- [x] 4.4 确认业务代码里不再有数字物品 id：`get_inventory_hotkeys?\(` 与 `item_id.*== *\d` 的 grep 结果中没有数字字面量实参；补一条单测断言 `fishing_rod` 的快捷键与 inventory 第 4 格的 `inventory_slots` 一致

## 5. 局内特殊任务迁移到路线

- [x] 5.1 `InputController` 新增 `walk_points(points, stop_event)`（walk → `move_to_minimap_point`，teleport → `go_through_teleport`，直接取字段不补默认值，不自行绑定、不按 F1）；用 mock dm 写单测验证调用顺序与参数，`uv run pytest tests/unit` 通过
- [x] 5.2 `ingame_special.py`：`__init__` 中 `EntityRegistry.from_cfg(full_cfg).route("forest_city.fishing_spot")` 取出路线（失败即抛错，声望前终止）；`_walk_to_fishing_spot` 在原 `set_client_size` → `bind_window` 上下文内调用 `walk_points`；删除 `ingame_special.toml` 的 `[this.fishing_spot]` 段；验证：`uv run python -m GameBot.config lint` 无错误，`uv run python -m GameBot.config dump war3.jiubing2.tasks.festival.ingame_special_善木木` 不再含 `fishing_spot` 任务段且 `scenes.forest_city.routes.fishing_spot` 存在；补单测：路线不可用时构造即报错
- [ ] 5.3 实机回归（需游戏窗口；先由用户确认实机环境已搭好、获准后再跑）：英雄在森之城内（任意位置），以 `enable_reputation=false` 运行 `uv run python -m GameBot.runner.tasks.war3.jiubing2.festival.ingame_special ingame_special_<玩家名>`，确认走到鱼点后正常抛竿

## 6. 文档与收尾

- [x] 6.1 更新 `docs/modules/config.md`（items 新字段与 `cd` 必填、`todo` 占位约定、`todos` CLI、位置写法、路线键控表与变体覆盖示例）、`docs/guides/new-task.md`（物品按 key 引用），并在 `AGENTS.md` 编码规范加一行"代码引用物品用 `ItemTable` key，禁止写数字 id"；人工复核文档与实现一致
- [x] 6.2 全量回归：`uv run pytest`、`uv run pytest tests/integration`、`uv run ruff check src tests`、`uv run python -m GameBot.config lint` 全部通过

## 7. 路线/锚点模型修订（积木编排设计讨论结论，见 design.md「修订」节）

> 背景：与 `add-block-orchestration` 的设计讨论推翻了胖路线/跨场景路线模型，本组在本变更内返工。

- [x] 7.1 Registry 模型修订：路线 `from`/`to` 强制同场景具体锚点（区域起点仅物品边 `ingame.*`）；`points` 可选（缺省用 `to` 接近数据直接走）；`time`/`walk_mode` 路线级；锚点自带 `mini_coords`/`coords`/`walk_offset`；场景全部锚点在 `anchors` 统一列出（锚点即实体记录：位置+交互数据一体，原 npcs 表与 resurrection_stone.point/skill、endless_npc.point/skill 并入），与同键 `edges.teleport` 条目关联（坐标双写须一致）；`edges.teleport.<id>` 支持 `to` 字段（双向互指）；传送边字段为 `trigger`/`walk_mode`/`time`/`to`/`desc`（走法与耗时是边属性），圈位置收归同键锚点（传送点解析时合并）；路线 `from` 支持 `<场景>.*` 区域起点（接近走段并入路线表，原 edges.walk 取消；仅业务导航接近用——任务积木内部的接/交走段写任务自身 `npc_walk_*`/`points`，不在场景文件重复），锚点弃用字段全部收回，消费方走 `scene_anchor_view` 合并视图；新增 `war3.jiubing2.edges.session.*` 层间会话边（enter_game/leave_game 单向，跨层显式 from/to）；场景文件五段式（extends/requires + `[this]` + `[this.anchors]` + `[this.edges.*]`）；更新 `tests/unit/test_entity_registry.py` 与 spec/design 对应条目
- [x] 7.2 TOML 数据修订：`menethil.landing` → `menethil.resurrection_stone`（物品表 landing 引用同步）；`menethil.forest_waygate` 加 `to = "forest_city.menethil_waygate"`、`palace_waygate` 加 `to = "palace.entrance"`；`forest_city` 加 `[this.edges.teleport.menethil_waygate]`（trigger=walk，[260,993]/[1326,280]，to = `menethil.forest_waygate`）+ `edges.routes.diana`（from=menethil_waygate, to=diana, time=5, walk_mode=2）；删除 `routes.forest_city_diana` 与 `routes.palace_entrance`（传送边已覆盖）；`blackstone_city` 补 `stigmata` 锚点；`diana.time=5` 迁入 `routes.diana.time`；`fishing_spot` 坐标上收到锚点、路线起点改 `diana`（声望循环停在狄安娜交任务后衔接钓鱼，传送圈→鱼点由 routes.diana + routes.fishing_spot 组合，time 标 todo 待实测）；各场景 npcs 数据与 `resurrection_stone.point/skill`、`endless_npc.point/skill` 并入 `anchors`（任务格/board/skill/boss_rift 交互字段随锚点条目），消费方 `scenes.*.npcs.*`/`scenes.*.resurrection_stone.*`/`scenes.*.endless_npc.*` 读取路径同步改到 `scenes.*.anchors.*`
- [x] 7.3 `npcs.*.time`/`walk_mode` 标记弃用（过渡期保留可读）；消费方（daily_reputation/upgrade_stigmata 走位）改造挪到 `add-block-orchestration` 4.2
- [x] 7.4 修订后回归：`entity_registry check` 通过；`uv run python -m pytest`、`ruff check`、`config lint` 全绿；同步 `docs/modules/config.md` 与 spec.md 中被修订的条目

## 8. 统一导航图寻路（移除任务内联 steps）

- [x] 8.1 `EntityRegistry` 新增 `NavigationEdge`/`NavigationPath` 与 `navigation_edges`：物品 `landing`、场景内路线、显式 `to` 传送边统一成有向带权图；实现 `find_path`（总耗时优先、边数次之、区域目的地覆盖即达、`allowed_items` 过滤）；补 `tests/unit/test_entity_registry.py` 路径搜索用例与 `tests/integration/test_entity_registry.py` 真实三鱼点/进森路径断言
- [x] 8.2 `SceneNavigator` 新增 `travel_to`：按背包可解析快捷键的旅行物品自动寻路、自准备/绑定窗口并逐边执行；同一寻路执行能力供已绑定上下文复用，`enter_palace` 改为自动寻路且不嵌套绑定；新增 `tests/unit/test_scene_navigator.py`
- [x] 8.3 移除任务内联 steps：`daily_reputation.toml` 的 `transfer_to_forest` 只保留 `enabled/destination`，`ingame_special.toml` 钓鱼点只保留 `key/label/destination`；`daily_reputation.py`/`forest_reputation.py`/`ingame_special.py` 改用目的地与启动前路径预检；更新相关单测
- [x] 8.4 同步文档与派生数据：更新 `docs/modules/config.md`、`docs/tasks/fishing.md`、`docs/tasks/reputation.md`、`docs/modules/tasks.md`；路线图渲染改为路线有向；重新生成 `config_ui/frontend/src/store/snapshot.json`；同步本变更 spec/design
- [x] 8.5 回归验证：`uv run pytest tests/unit`、`uv run pytest tests/integration`、`entity_registry check`、`config lint`、`ruff check` 通过
