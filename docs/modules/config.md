# 配置系统

> 源码位置：`src/GameBot/config/`

## 职责

把 `config/data/` 下的 TOML 文件按依赖关系解析、合并成配置字典，再按当前用户上下文
（方案补丁、账号、浮窗偏移）应用覆盖。入口一次 `load_task` 拿到完整配置闭包，注入任务类和业务对象。

用户层配置不落在 TOML：账号/方案/补丁存于用户配置库（SQLite，见 `store/`），
由配置器（`config_ui` + config_server，见 docs/modules/config-ui.md）编辑；
运行侧经 `activate_profile`/`set_user_context` 注入合并链。

## 对外能力

- **加载配置**：`config.load_task(name) → dict`，返回依赖闭包合并结果
  （任务、命名空间均可作入参，如 `"kk"`/`"base"`）
- **返回值即唯一真相**：无全局"当前配置"——入口把 dict 注入业务对象；
  工具模块、子进程等拿不到注入的，自行 `load_task`
- **路径解析**：`config.resolve_path(value)` 相对路径 → project_root 绝对路径
- **自动处理**：物品名→item_id 解析（hero `inventory` 与任务路径点
  `actions` 中 `type="item"` 的 `item = "..."` 写法统一解析，`item` 可写显示名、
  别名 `aliases` 或稳定 `key`，业务侧只读 `item_id`）、快捷键格子注入
- **占位约定**：`collect_todos(node)` 识别 `todo` 占位标记（见下文"占位约定"）

## 引擎架构

`src/GameBot/config/system/`，mixin 组合：

| 模块 | 职责 |
|------|------|
| `base.py` | `ConfigurationError` + 常量（`EXCLUSIVE_NAMESPACES`、`CONTROL_KEYS`） |
| `loader.py` | 文件加载缓存、配置名→路径映射、`[this]` 展开、命名空间拆分 |
| `resolver.py` | DFS 后序依赖解析、循环依赖检测、extends 分层约束 |
| `builder.py` | 按加载顺序合并、深度合并、英雄互斥、provenance 记录 |
| `derive.py` | `get_task_view`（任务视图）、`resolve_item_names`/`resolve_action_item_names`（物品名/别名/key→item_id）、`resolve_bind_cfg`/`force_bind_mode`（bind 调用时选择）、`collect_todos`（占位收集） |
| `remap.py` | `deep_merge` 深合并工具（exe 入口等复用） |
| `core.py` | `Config` 单例（纯加载器）：`load_task` / `resolve_path` / `get_provenance` / `set_user_context`（方案补丁上下文注入） |

用户层持久化在 `src/GameBot/config/` 根：`store/`（SQLite 库：accounts/profiles/overrides）、
`profiles.py`（方案激活/复制）、`patches.py`（补丁 diff/写入/链节点解析）、
`migrate_legacy.py`（旧体系一次性迁移工具，仅历史留存）。

## 继承规则

### 1. extends → 线性加载顺序

- `extends = ["war3.jiubing2", "..."]` 声明依赖，DFS 后序展开：依赖在前、自身最后
- 每个文件只加载一次（类似 import），**位置越靠后优先级越高**，同名键深度合并
- 任务/变体文件天然压轴，所以它的字段覆盖一切底层默认

### 2. 段落落点（TOML → dict）

| TOML 写法 | 落点 | 说明 |
|---|---|---|
| `[this]` / `[this.x]` | 文件路径点化 + `.x` | 自身命名空间一律用 `[this]`；`kk.toml` 的 `[this.room]` → `cfg["kk"]["room"]` |
| `[war3]`/`[kk]`/`[hero]`/`[war3.jiubing2.*]` | 对应命名空间路径 | **绝对寻址补丁**：给闭包内其他节点打补丁（如变体 `[kk] bind_mode`）；写**自身**完整路径会被拦截报错 |
| 顶层裸键 | 报错 | 除 `hero` 外无共享区，必须归入命名空间 |
| `hero` | `cfg["hero"]` | 唯一顶层键 |

命名空间根 = 显式注册表 `NAMESPACE_ROOTS`（base/kk/war3/web）；
新增任务/英雄/变体文件无需登记，新增一级命名空间才要登记。

### 3. 合并语义

| 节点 | 合并方式 |
|---|---|
| 普通节点 | 深度合并：dict 递归，标量/list 后者整覆盖 |
| `[hero]` | **浅合并**：子键整表覆盖——变体写 `[hero.shard]` 必须写全字段 |
| `heroes.*` | **互斥**：后加载的英雄清除前一英雄全部节点，只留一个 |

### 4. 任务视图 `get_task_view(cfg, task_name)`

沿 extends 链深合并 `war3.jiubing2.tasks.*` 节点（基任务在前、变体在后）：
变体不写的参数自动继承。只合并任务节点——编排任务调子任务参数
用绝对寻址段打到子任务节点，不进任务视图。非任务入参返回空 dict。

### 5. 用户层方案与补丁（多开机制）

用户差异配置不落在 TOML——账号/方案/补丁存于用户配置库（SQLite）：

- **方案（profile）**：一个"任务 + 账号 + 定制补丁集"的组合，如 `endless_善木木`。
  每个方案属于一个任务类型，下挂若干 dot-path 补丁（如 `endless_single.max_level = 46`、
  `hero.card.use_index = [1,2,3]`）；补丁打在原生持有该键的最深继承链节点上
- **账号（account）**：KK 登录账号实体，含 `float_y`（浮窗偏移，激活方案时自动注入
  `base.float_window.y`）与备注；方案的 `target_player` 即账号名
- **全局补丁**：`profile_id IS NULL` 的补丁对所有方案生效
- **英雄适配仍是工厂层 TOML**：如 `wind_dragon.paladin_wind_dragon`（圣骑士风龙）
  是继承链上的普通任务节点，方案选它作任务类型即可——英雄差异与玩家差异天然分离

多开 = 同一任务类型建多个方案（各绑各的账号），分别启动各自 exe；
exe 启动弹方案选择窗口（`runner/ui/config_select.py`，读库列方案），
选定后 `activate_profile` 把补丁集注入 `set_user_context`，合并链在 TOML 闭包之上应用覆盖。
多开必须后台绑定（`bind_mode="background"` 补丁）；浮窗偏移随账号自动错开。

启动：exe 入口统一走 `runner/exe_entry.py::exe_entry_setup`（选择窗口 → 激活方案 →
合并 cfg）；任务内部用 `get_task_view(cfg, task_name)` 取合并后的任务视图。

## 读取速查

```python
# 运行侧（exe 入口/任务模块）：先激活方案再加载
profile = activate_profile(profile_id, conn)          # 注入补丁/账号/float_y 上下文
cfg = config.load_task("war3.jiubing2.tasks.endless.endless")
war3_cfg, kk_cfg, hero_cfg = cfg["war3"], cfg["kk"], cfg["hero"]   # 注入业务对象
task_cfg = get_task_view(cfg, task_name)      # 任务自身参数（extends 链合并 + 补丁覆盖）
bind_cfg = resolve_bind_cfg(kk_cfg)           # 按 ns.bind_mode 选前/后台参数表
```

定位某个值在哪个节点、被谁覆盖：用下文 `dump`/`explain`/`order` CLI。

## 调用规范

- ✅ `main()` 调 `load_task` **一次**，返回 dict 注入任务类构造函数，再分发到业务对象
- ✅ 原子任务由上层注入 `combat.cfg`（完整闭包）和自身配置段
- ❌ 业务代码/任务类 `__init__`/顶层调度器禁止 `load_task` 和直接索引原始配置
- ✅ 例外：拿不到注入的工具模块（推理客户端、dm_bridge 子进程）自行 `load_task(<命名空间>)`

## 关键约束

- 用户层补丁（DB）覆盖英雄背包、目标物品、巡逻轮数等用户可调参数；
  `set_user_context` 变更后缓存自动失效
- extends 分层约束（告警阶段）：低层文件不得 extends `tasks.*`；task→task 允许
- `name`/`extends` 是文件级控制键，不参与合并；`dependencies` 已废弃报错
- 绑定参数不预写 `ns.bind` 派生字段，调用点 `resolve_bind_cfg(ns_cfg)` 实时选表；
  需要强制模式时可用 `force_bind_mode(cfg, "background")`（如手动测试脚本）
- 配置值不要硬编码进代码；物品快捷键从 `hero.inventory` 取
- 代码引用物品用 `ItemTable` 的 key（`ItemTable.from_cfg(cfg).item_id("pet_food")`），禁止写数字 id

## 物品表（`jiubing2.toml` 的 `items`）

物品定义的唯一来源，web 前端与 `load_task` 读同一张表：

```toml
items = [
  {id = 0, key = "pickup", name = "拾取", cd = 0},
  {id = 4, key = "menethil_scroll", name = "米奈希尔传送卷轴", cd = 32, delay = 4,
   landing = "menethil.resurrection_stone", aliases = ["米奈希尔传送券"]},
]
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | 是 | 数字持久化标识（`hero.inventory`/用户补丁的 `item_id`），**不得重新编号** |
| `key` | 是 | 稳定字符串标识（ASCII 小写下划线），代码与编排按它引用 |
| `name` | 是 | 显示名，只在这里定义；不得含 `.`/`*`/空白；改名时旧名放 `aliases` |
| `cd` | 是 | 冷却秒数（非负，**无缺省值**，是使用前置条件而非耗时）；未实测的估计值标 `todo = ["cd"]` |
| `delay` | 否 | 施法延迟秒数（非负）：使用到落点的耗时，即物品边代价 |
| `landing` | 否 | 使用后到达的位置（只有传送卷有），须是具体位置 `<场景>.<锚点>` |
| `aliases` | 否 | 旧名/别名列表 |

id/key/显示名/别名在物品之间互不冲突，`ItemTable` 构建时检查。

## 实体注册表与位置写法

`runner/business/war3/jiubing2/entity_registry.py`：`ItemTable`（只读物品表）与
`EntityRegistry`（层级/场景/锚点/路线/传送边 + 物品表），由已加载的 cfg 闭包构建，不 `load_task`。

- **层级**：`jiubing2.toml` 的 `[this.layers.<id>]`（`kk_room` KK房间、`ingame` 局内），只有 id 与显示名，不挂锚点
- **场景**：各 `scenes/<场景id>.toml` 的 `[this]` 顶层字段（`name`、`layer`、可选 `aliases`），
  场景 id = 文件名。**场景全部锚点在 `[this.anchors]` 统一列出**，每条目写 `name`/`desc`/
  `aliases` 与接近数据 `mini_coords`/`coords`/`walk_offset`。**锚点即实体记录**：NPC 的交互
  数据（任务格 `*_grid`、`board`/`skill` 子表、`boss_rift_coords` 等）也写在锚点条目上；
  与同键 `edges.teleport.<id>` 条目关联（锚点即该传送圈，`name`/`desc`/坐标缺省继承条目值，
  两边都写时必须一致否则报错）；未在 `anchors` 列出的 teleport 条目不作锚点
- **位置（状态）写法**：点分两段，每段接受 id / 显示名 / 别名

| 类型 | 写法 | 含义 |
|---|---|---|
| 具体位置 | `forest_city.diana` / `森之城.狄安娜` | 场景内的锚点 |
| 区域 | `forest_city.*` / `局内.*` | 区域内任意位置 |
| 层级 | `KK房间` | 没有场景的层级本身 |

  有场景的层级只能写 `局内.*`；层级不挂锚点（出生点写 `酒馆.出生点`）；三段及以上报错。
  `covers(required, provided)` 判断位置是否落在范围内（如 `森之城.鱼点` 落在 `局内.*`）。
- **闭包延迟校验**：引用当前闭包外的场景不在构建时报错，查询/使用时才报"场景不在当前配置闭包"
  （提示需要 extends 的 `war3.jiubing2.scenes.<id>`）；场景名拼错由全量校验发现：
  `uv run python -m GameBot.runner.business.war3.jiubing2.entity_registry check`

### 路线（以 id 为键的表，只走场景内）

写在 `from` 所属场景的文件里，以 `<场景id>.<路线id>` 引用（路线 id = 终点）。`from`/`to` 必须同为
本场景**具体锚点**（区域起点仅物品边 `ingame.*` 用；`*`-from 路线的固定耗时必然造假）。
跨场景移动拆"路线→传送边→路线"，由编排器拼接，`time` 各自独立：

```toml
# scenes/forest_city.toml
[this.edges.routes.diana]
from = "forest_city.menethil_waygate"   # 本场景具体锚点
to = "forest_city.diana"                # 本场景具体锚点
time = 5                                # 路线级耗时（选路代价 + 点缺省等待）
walk_mode = 2                           # 路线级走法（0右键 / 1A+左键 / 2M+左键）
# points 省略 = 用 to 锚点的接近数据（mini_coords/coords/walk_offset）直接走
```

显式 `points` 时每个点恰好是一种：普通走点（`mini_coords`/`coords` 必填，`walk_mode`/`time`
可覆盖路线级值）、`teleport`（引用 `edges.teleport.*` 条目）、`npc`（引用 `anchors.*`
锚点点位，coords + walk_offset）；字段不全在构建时报错，执行时不补默认值。执行用
`War3Business.walk_points(route.points)`，须在调用方的 `bind_window` 上下文内调用。

### 接近走段（from = "场景.*" 的路线）

`walk_mode`/`time` 是边属性（怎么走/走多久），不属于锚点（位置）。"场景内任意位置 → 锚点"
的接近走段就是一条 `from` 为区域起点的**场景内路线**（业务导航用，如卷轴落地→复活石、
皇宫入口→无尽NPC）：

```toml
# scenes/menethil.toml
[this.edges.routes.resurrection_stone]
from = "menethil.*"                  # 区域起点 = 场景内任意位置
to = "menethil.resurrection_stone"
walk_mode = 2
time = 2
```

**任务积木内部的走段不在此定义**：任务"走到 NPC 接/交任务"的接近参数写任务自己的
`[this]`（`npc_walk_mode`/`npc_walk_time`），沿途走段写 `[[this.points]]`——场景级重复
定义会与积木内数据漂移。消费方用 `entity_registry.scene_anchor_view(scfg, aid)` 取"锚点
位置 + 接近路线参数"合并视图；路线点内 `npc` 引用只取锚点位置（`walk_offset` 应用），
走法/耗时用路线级值。

### 传送边（edges.teleport.<id> = 圈 + 单向边）

`[this.edges.teleport.<id>]` 条目是同键锚点（圈）出发的一条边，写边字段：
`trigger`（`walk`=踩圈即传 / `click`=右键物体，如裂隙/复活石技能传送——click 边是
单向条件边，可用 `needs = "传送戒指"` 之类标注前置特权）、`walk_mode`/`time`（走到圈的
走法 + 踩圈后转场等待——走法与耗时是边属性，供场景内路过该圈的路线点/执行器使用；
图上不画隐式 `scene.*` 接近边，到达圈必须走具体路线）、`to`（对侧的圈锚点）、
`reach`（可选，枢纽可达区域如 `ingame.*`——复活石技能传送板/森林圈这类"到达后
可去整片区域"的声明，图上一律画成虚线枢纽边；可用 `reach_desc` 写说明）、`desc`；
圈的位置写在同键 `anchors.<id>` 上（`mini_coords`/`coords`，传送点解析时自动合并；
边也可写坐标覆盖，双写必须一致，无同键锚点时接近坐标缺源）。两个方向各自的条目
互指才构成双向。

```toml
# scenes/menethil.toml                            scenes/forest_city.toml
[this.edges.teleport.forest_waygate]              [this.edges.teleport.menethil_waygate]
to = "forest_city.menethil_waygate"               to = "menethil.forest_waygate"
```

查落点用 `EntityRegistry.teleport_to("menethil.forest_waygate")`（目标场景不在闭包时才报错）。

### 会话边（edges.session.<id> = 跨层单向边，进出游戏）

层间过渡写在 jiubing2.toml（不属于任何场景）：`from`/`to` 可为裸层级（`kk_room`）、
区域（`ingame.*`）或具体锚点，`time` 必填：

```toml
# jiubing2.toml
[this.edges.session.enter_game]
from = "kk_room"        # KK 房间开图
to = "tavern.spawn"     # 落在酒馆出生点
time = 60               # 读图+选英雄耗时（读档/圣痕/卡片/技能选择是这条边的执行内容）

[this.edges.session.leave_game]
from = "ingame.*"
to = "kk_room"
time = 5
```

单边即单向；闭包外端点按延迟校验处理（可用 `EntityRegistry.session_edges` 查询）。

路线可按字段覆盖单条（不必整表重写）——工厂层用后继 TOML 节点 extends 覆盖，
用户层用等价的 dot-path 补丁（配置器路线编辑器自动生成）：

```toml
# tasks/festival/ingame_special_xxxx.toml（工厂层后继节点示例）
[war3.jiubing2.scenes.forest_city.edges.routes.fishing_spot]
points = [{mini_coords = [140,960], coords = [950,460]}]
```

## 占位约定（todo）

- `todo = true`：整条数据是占位；`todo = ["字段", ...]`：列出的字段是占位；其他值视为无占位
- 只标新增的未实测估计值；已有 `# TODO` 注释保持原样，不转换
- 消费方按键取值，多一个 `todo` 键不影响读取；注册表只列出占位、不拦截使用
- 列出闭包内全部占位：`python -m GameBot.config todos <配置名>`
  （列表元素路径优先用 `[key]`，其次 `[id]`，最后下标，如 `war3.jiubing2.items[menethil_scroll]  [cd]`）
- 按实体查：`EntityRegistry.item_todos(key)`、`route_todos(ref)`（含被引用的传送/NPC 条目）

## 排障工具（CLI）

```bash
python -m GameBot.config order <配置名>                  # 依赖闭包线性加载顺序
python -m GameBot.config explain <配置名> <dot路径>      # 键的值与写入来源链
python -m GameBot.config dump <配置名> [--out f.json] [--annotate]  # 导出合并结果
python -m GameBot.config lint                            # 结构校验全部 TOML
python -m GameBot.config todos <配置名>                  # 列出闭包内全部 todo 占位
python -m GameBot.config new <配置名>                    # 生成任务/变体模板
python -m GameBot.runner.business.war3.jiubing2.entity_registry check  # 实体注册表全量校验
```

provenance 来源名：TOML 配置名 / `user_configs.json` / `<派生:xxx>`（inventory_slots 注入、物品名→item_id）。
代码侧：`config.get_provenance(task_name)` → `{dot_path: [来源链]}`。

## 关联文档

- [新增英雄配置](../guides/new-hero.md)
- [新增任务](../guides/new-task.md)
- [大漠插件绑定模式](../domain/dm-plugin.md)
