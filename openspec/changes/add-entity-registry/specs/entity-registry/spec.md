# Spec Delta

## Purpose

九种兵器2 地图实体注册表：把物品、层级、场景、锚点、路线统一成"稳定 id + 显示名"的可查询数据，
并定义位置状态（`区域.锚点`）的解析与范围包含判断，以及占位数据（todo）的识别约定，供积木与编排衔接使用。

## ADDED Requirements

### Requirement: 物品定义唯一来源

系统 SHALL 以 `war3/jiubing2/jiubing2.toml` 的 `items` 表作为物品定义的唯一来源。每个物品条目
MUST 包含数字 `id`、稳定字符串 `key`（ASCII 小写下划线）、显示名 `name`、冷却秒数 `cd`（非负数，
不设缺省值）；可选字段为 `landing`（使用后到达的位置，只有传送类物品有）、`delay`（使用到落点的耗时，
作为物品边代价）、`aliases`（旧名/别名列表）。
`landing` 必须是注册表能解析的具体位置。数字 `id` 作为持久化标识，不得重新编号。

#### Scenario: 传送卷带落点
- **WHEN** 查询 key 为 `menethil_scroll` 的物品
- **THEN** 系统返回 id=4、显示名"米奈希尔传送卷轴"、`landing` 解析为 `米奈希尔.米奈希尔复活石`（id 形式 `menethil.resurrection_stone`）、`cd` 为配置值

#### Scenario: 落点引用未知锚点
- **WHEN** 某物品的 `landing` 指向闭包内场景中不存在的锚点
- **THEN** 系统在构建注册表时报错，错误信息含物品 key 与无法解析的落点文本

#### Scenario: 缺少必填字段
- **WHEN** `items` 中某条目缺少 `key` 或 `cd`，或 `key` 不符合 ASCII 小写下划线格式，或 `cd` 为负数
- **THEN** 系统在构建物品表时报错并指出该条目的 id 与 name

### Requirement: 物品引用解析

系统 SHALL 支持用 `key`、显示名、别名或数字 id 引用物品，并都解析到同一个物品。配置中的
`item = "..."` 写法（`hero.inventory` 与 `type="item"` 动作）MUST 同时接受显示名、别名和 key，
解析结果仍写为数字 `item_id`。引用不到任何物品时，物品表查询 MUST 报错；配置解析阶段
MUST 保持现有行为（记录告警，条目保持不变）。

#### Scenario: 别名解析
- **WHEN** inventory 条目写 `item = "米奈希尔传送券"`，且该名称在 `menethil_scroll` 的 `aliases` 中
- **THEN** 加载后该条目的 `item_id` 为 4

#### Scenario: key 解析
- **WHEN** inventory 条目写 `item = "fishing_rod"`
- **THEN** 加载后该条目的 `item_id` 为 7

#### Scenario: 未知物品查询
- **WHEN** 代码按 key `no_such_item` 查询物品
- **THEN** 系统抛出明确的查找错误，错误信息含该引用文本

### Requirement: 业务代码不写死物品 id

系统 SHALL 让业务代码通过物品 `key` 经物品表取得数字 id 后再查物品栏快捷键，业务代码中
MUST NOT 出现以数字字面量表示的物品 id。只需要物品的使用方 MUST 只依赖物品表，不因场景或路线
配置错误而构建失败。物品栏快捷键查找的现有行为（按 `hero.inventory` 匹配 `item_id`、多个匹配时
随机取一个、找不到返回空）MUST 保持不变。

#### Scenario: 钓鱼找鱼竿
- **WHEN** 钓鱼任务启动，`hero.inventory` 中有 `item = "鱼竿"` 在第 4 格
- **THEN** 钓鱼任务得到的快捷键与第 4 格的 `inventory_slots` 快捷键相同

#### Scenario: 显示名改名不影响代码
- **WHEN** 把物品"宠物食物"的显示名改为新名，并把旧名放入该物品的 `aliases`（key 与 id 不变）
- **THEN** 业务代码按 key `pet_food` 仍能找到对应快捷键，配置中按旧名写的 inventory 仍解析为同一 `item_id`

### Requirement: 层级注册

系统 SHALL 在 `jiubing2.toml` 中声明顶层层级，至少包括 `kk_room`（显示名"KK房间"）和
`ingame`（显示名"局内"）。层级只有 id 与显示名，MUST NOT 直接挂锚点。没有任何场景的层级
（如 KK房间）MUST 可以作为单独的层级状态使用；有场景的层级只能以区域形式 `<层级>.*` 使用。

#### Scenario: 层级状态
- **WHEN** 解析状态文本 `KK房间`
- **THEN** 系统得到层级 `kk_room` 的层级状态

#### Scenario: 有场景的层级不能单独使用
- **WHEN** 解析状态文本 `局内`
- **THEN** 系统报错，提示应写成 `局内.*` 或 `<场景>.<锚点>`

#### Scenario: 层级不挂锚点
- **WHEN** 解析状态文本 `局内.出生点`
- **THEN** 系统报错，提示锚点须写在场景下（如 `酒馆.出生点`）

### Requirement: 场景注册

系统 SHALL 让每个 `scenes/*.toml` 用 `[this]` 顶层字段声明场景：显示名 `name`、所属层级 `layer`
（必须是已注册层级的 id）、公共锚点 `anchors`、可选 `aliases`。场景 id MUST 取场景文件名（如
`forest_city`）。场景的全部锚点 MUST 在 `anchors` 中统一列出——**锚点即实体记录**：位置数据
（`name`/`desc`/`aliases`/接近数据 `mini_coords`/`coords`/`walk_offset`）与交互数据（任务格
`*_grid`、`board`/`skill` 子表、`boss_rift_coords` 等，注册表不校验交互字段）写在同一条目；
场景文件不再单独设 `npcs` 表。锚点与同键 `edges.teleport.<id>` 条目 MUST 视为同一实体（锚点即
该传送圈）：`name`/`desc`/接近坐标缺省时继承条目值，两边都写时 MUST 一致否则构建报错；未在
`anchors` 列出的 teleport 条目 MUST NOT 成为锚点。出生点 MUST 注册为酒馆场景（`tavern`）的
锚点 `spawn`。

#### Scenario: NPC 锚点（实体记录）
- **WHEN** `forest_city` 的 anchors 声明 `diana`（`name = "狄安娜"`、desc、接近坐标、`beast_grid`）
- **THEN** `森之城.狄安娜` 解析为锚点 `forest_city.diana`；`beast_grid` 等交互字段随条目对
  消费方可读，注册表不校验

#### Scenario: 传送圈同键锚点
- **WHEN** `menethil` 的 anchors 声明 `forest_waygate`（不写 name，带与条目一致的坐标）
- **THEN** `menethil.forest_waygate` 与 `米奈希尔.远古森林外围入口（传送圈）` 都解析为同一场景锚点

#### Scenario: 同键坐标不一致
- **WHEN** 锚点 `forest_waygate` 的 `coords` 与同键 `edges.teleport.forest_waygate` 的 `coords` 写成不同值
- **THEN** 构建注册表报错，指出不一致的字段与两处取值

#### Scenario: 未声明的传送条目不是锚点
- **WHEN** 场景有 `edges.teleport.orphan_gate` 条目但 `anchors` 未声明同键锚点
- **THEN** `场景.orphan_gate` 不能解析为位置状态（传送边仍存在于 `teleports()`）

#### Scenario: 出生点属于酒馆
- **WHEN** 解析状态文本 `酒馆.出生点`
- **THEN** 系统得到场景 `tavern`、锚点 `spawn` 的具体状态，且该状态落在 `局内.*` 范围内

#### Scenario: 场景层级不存在
- **WHEN** 某场景的 `layer` 写了未注册的层级 id
- **THEN** 系统在构建注册表时报错并指出场景 id

#### Scenario: 闭包外场景不可见
- **WHEN** 注册表由某个任务的配置闭包构建，而该闭包没有包含 `scenes.palace`
- **THEN** 用 id 形式引用 `palace.menethil_waygate` 的查询报"场景不在当前配置闭包"错误，并提示需要 extends
  的配置名 `war3.jiubing2.scenes.palace`；用显示名引用时报"未知区域"错误并提示可能未 extends

### Requirement: 跨场景引用按闭包延迟校验

系统 SHALL 允许路线点引用、物品落点、传送条目 `to` 指向当前配置闭包之外的场景：构建注册表时
这类引用 MUST NOT 报错，而是把对应路线/落点标为"当前闭包不可用"；只有查询或使用它们时才报
"场景不在当前配置闭包"错误。引用闭包内实体但写错（锚点、传送条目、NPC 不存在）时，构建
MUST 立即报错。系统 SHALL 另提供覆盖全部 `scenes/*.toml` 的全量校验入口，用于发现指向根本不
存在的场景的引用。

#### Scenario: 闭包外的传送对侧
- **WHEN** 由只含米奈希尔、皇宫场景的闭包构建注册表，`menethil.forest_waygate` 的
  `to = "forest_city.menethil_waygate"`
- **THEN** 构建成功；查询该传送边落点时报"场景不在当前配置闭包"错误

#### Scenario: 全量校验发现坏引用
- **WHEN** 某传送条目的 `to` 写成 `forest_citty.diana`（不存在的场景），运行全量校验
- **THEN** 校验失败并指出传送条目和无法解析的场景 id

### Requirement: 命名唯一与别名

系统 SHALL 为每个实体维护"稳定 id + 显示名"，显示名只在定义处出现一次，旧名进别名表。
所有 id MUST 为 ASCII 小写下划线；显示名与别名 MUST NOT 含 `.`、`*` 或空白。
同一命名空间内（物品之间；层级与场景之间；同一场景的锚点之间；同一场景的路线之间），id、显示名、别名
MUST 互不冲突；冲突或含非法字符时系统 MUST 在构建时报错并列出冲突双方或非法名称。`*` 为保留字，
MUST NOT 用作任何 id、显示名或别名。

#### Scenario: 显示名冲突
- **WHEN** 两个物品的显示名相同，或一个物品的别名与另一物品的显示名相同
- **THEN** 构建物品表报错，错误信息列出两个物品的 key

#### Scenario: 显示名含分隔符
- **WHEN** 某锚点显示名写成 `鱼点.北`
- **THEN** 构建注册表报错，指出该锚点与非法字符 `.`

#### Scenario: 旧场景名可解析
- **WHEN** 某场景声明 `aliases = ["旧名"]`，查询状态 `旧名.某锚点`
- **THEN** 解析结果与用当前显示名查询相同

### Requirement: 状态解析与规范化

系统 SHALL 把位置状态文本解析成规范状态，写法为点分段，支持三类：具体位置 `<场景>.<锚点>`、
区域 `<场景或层级>.*`、层级 `<无场景的层级>`。每一段都 MUST 同时接受稳定 id、显示名和别名；
三段及以上 MUST 报错。规范状态 MUST 能输出 id 形式（如 `forest_city.diana`）和显示形式
（如 `森之城.狄安娜`），两种形式解析后相等。

#### Scenario: id 与显示名等价
- **WHEN** 分别解析 `forest_city.diana` 和 `森之城.狄安娜`
- **THEN** 两个结果相等，显示形式都是 `森之城.狄安娜`

#### Scenario: 锚点不属于该场景
- **WHEN** 解析 `森之城.守卫队长`（守卫队长只在黑石城注册）
- **THEN** 系统报错，提示该锚点在森之城中不存在

#### Scenario: 场景名单独使用
- **WHEN** 解析 `森之城`
- **THEN** 系统报错，提示应写成 `森之城.*` 或 `森之城.<锚点>`

#### Scenario: 段数过多
- **WHEN** 解析 `局内.森之城.狄安娜`
- **THEN** 系统报错，提示位置只能写两段

### Requirement: 状态范围包含

系统 SHALL 提供 `covers(required, provided)` 判定"位置 provided 是否落在范围 required 内"，规则如下：
- required 为具体位置：provided 必须是完全相同的具体位置
- required 为区域 `X.*`：provided 为具体位置时，其场景须为 X 本身或属于层级 X；provided 为区域 `R.*` 时，
  R 须为 X 本身，或 R 是属于层级 X 的场景
- required 为层级：provided 必须是同一层级
- 其余组合均不落在范围内

#### Scenario: 层级区域包含场景锚点
- **WHEN** 判定 `森之城.鱼点` 是否落在 `局内.*`
- **THEN** 结果为是（森之城属于局内）

#### Scenario: 层级区域包含场景区域
- **WHEN** 判定 `森之城.*` 是否落在 `局内.*`
- **THEN** 结果为是

#### Scenario: 大区域不落在小区域
- **WHEN** 判定 `局内.*` 是否落在 `森之城.*`
- **THEN** 结果为否

#### Scenario: 区域不落在具体位置
- **WHEN** 判定 `森之城.*` 是否落在 `森之城.狄安娜`
- **THEN** 结果为否

#### Scenario: 跨层不包含
- **WHEN** 判定 `KK房间` 是否落在 `局内.*`
- **THEN** 结果为否

### Requirement: 场景路线

系统 SHALL 支持在场景 TOML 中用以 id 为键的表 `[this.edges.routes.<路线id>]` 声明路线，以
`<场景id>.<路线id>` 引用。路线 MUST 只走场景内：`from` MUST 为声明场景内的具体锚点或
`<本场景>.*` 区域起点（表示"场景内任意位置 → to"的接近走段），`to` MUST 为声明场景内
的具体锚点。路线按声明方向执行；`points` 顺序本身就是移动脚本，MUST NOT 默认可逆。
跨场景移动 MUST 由局内导航图在物品边、场景内路线边与传送边上自动寻路拼接，而不是由任务配置
手写 `steps`。
`time`（预计耗时秒数，选路代价）与 `walk_mode` MUST 写在路线级；`points` MUST 为可选——
缺省表示"用 `to` 锚点的接近数据直接走"（锚点需带 `mini_coords`/`coords`，`walk_offset` 可选）。
显式 `points` 时每个点 MUST 恰好是以下三种之一：
- 普通走点：`mini_coords`、`coords`（`walk_mode`/`time` 点内可覆盖路线级值，缺省取路线级）
- 传送圈：`teleport = "<场景id>.<传送条目键>"`，被引用条目含 `mini_coords`、`coords`、`walk_mode`、`time`、`trigger`
- NPC：`npc = "<场景id>.<npc键>"`，被引用 NPC 含 `mini_coords`、`coords`，`walk_offset` 可选；
  锚点条目上的 `walk_mode`/`time` 为过渡字段（过渡期可读，点内作覆盖值）

查询得到的路线点 MUST 已解析为可直接执行的两类：走点（NPC 点/缺省走点已叠加 `walk_offset`，
`walk_mode`/`time` 已落定）和传送点（携带被引用 `teleport.*` 条目的全部字段）。引用不到的传送
条目或 NPC、点类型不明确、字段不全、`from`/`to` 解析失败或不满足上述约束时，系统 MUST 在构建
注册表时报错（闭包外场景的引用按"跨场景引用按闭包延迟校验"处理）。系统 SHALL 支持按引用查
路线，以及按当前位置列出可用路线（路线 `from` 包含该位置即可用）。

#### Scenario: from 不属于声明场景
- **WHEN** `forest_city.toml` 声明一条 `from = "menethil.resurrection_stone"` 的路线
- **THEN** 构建注册表报错，提示路线应声明在 `menethil` 场景配置中

#### Scenario: from 为本场景区域（接近走段）
- **WHEN** 某路线写 `from = "forest_city.*"`、`to = "forest_city.diana"`
- **THEN** 路线成立，表示从森之城任意位置走到狄安娜

#### Scenario: to 跨场景报错
- **WHEN** `menethil.toml` 声明一条 `to = "forest_city.diana"` 的路线
- **THEN** 构建注册表报错，提示 to 须为米奈希尔场景内的具体锚点

#### Scenario: 缺省走点取锚点接近数据
- **WHEN** 路线 `forest_city.diana` 不写 `points`，`to` 为 `forest_city.diana`，
  该锚点接近数据为 `mini_coords = [230,986]`、`coords = [936,432]`、`walk_offset = [0,100]`
- **THEN** 查询得到一个走点：坐标 `[936,532]`，`walk_mode`/`time` 取路线级值（2 与 5）

#### Scenario: NPC 点叠加偏移
- **WHEN** 路线点写 `npc = "forest_city.diana"`，该 NPC `coords = [936,432]`、`walk_offset = [0,100]`
- **THEN** 解析出的走点坐标为 `[936,532]`，`mini_coords` 取自该 NPC

#### Scenario: 走点字段不全
- **WHEN** 某普通走点缺少 `mini_coords`
- **THEN** 构建注册表报错，指出路线引用、点序号与缺失字段

#### Scenario: 迁入鱼点路线
- **WHEN** 查询路线 `forest_city.fishing_spot`
- **THEN** 起点为 `forest_city.menethil_waygate`、终点为 `森之城.鱼点`，路线级 `time = 15`、`walk_mode = 2`，
  唯一的点是原 `ingame_special.fishing_spot` 的坐标

#### Scenario: 传送引用不存在
- **WHEN** 某路线点写 `teleport = "menethil.no_such_gate"`
- **THEN** 构建注册表报错，指出路线引用和点序号

#### Scenario: 按锚点列出可用路线
- **WHEN** 查询当前位置 `forest_city.menethil_waygate`（森之城传送圈）可用的路线
- **THEN** 结果包含 `forest_city.diana` 与 `forest_city.fishing_spot`

#### Scenario: 变体按字段覆盖路线
- **WHEN** 某变体配置写 `[war3.jiubing2.scenes.forest_city.edges.routes.fishing_spot]` 只覆盖 `points`
- **THEN** 该变体闭包中路线 `forest_city.fishing_spot` 的 `points` 为覆盖值，`from`/`to` 与其他路线不变

### Requirement: 传送边

系统 SHALL 把 `[this.edges.teleport.<id>]` 条目视为一条"同键传送圈锚点 → `to`"的有向传送边；
英雄必须先通过场景内路线到达圈，不能从场景任意位置隐式触发。条目写边字段——
`trigger`（`walk`=踩圈即传 / `click`=右键物体）、`walk_mode`/`time`（走到圈的走法与转场耗时——
走法与耗时是边属性）、可选 `to = "<场景>.<锚点>"`（通常指向对侧的圈锚点）、`desc`；
圈的位置写在同键 `anchors.<id>` 上（`mini_coords`/`coords`，传送点解析时自动合并，
边上也可写坐标覆盖，双写须与锚点一致）。
两个方向各自的条目互相 `to` 才构成双向传送；单侧写 `to` 时该方向 MUST 视为单向边。
`to` 引用闭包外场景按延迟校验处理。系统 SHALL 提供按条目引用解析 `to` 为落点状态的接口。

#### Scenario: 双向传送圈互指
- **WHEN** `menethil.forest_waygate` 写 `to = "forest_city.menethil_waygate"` 且
  `forest_city.menethil_waygate` 写 `to = "menethil.forest_waygate"`
- **THEN** 两个方向的传送边都存在，编排可在两侧之间往返

#### Scenario: to 不是具体位置
- **WHEN** 某传送条目的 `to` 写成 `forest_city.*`（区域）
- **THEN** 构建注册表报错，提示 to 须为具体位置

### Requirement: 局内导航寻路

系统 SHALL 把局内移动统一构造成有向带权导航图，并提供 `find_path(start, destination, allowed_items)`：
- 有 `landing` 的物品生成物品边：起点为落点场景所属层级的区域（当前为 `ingame.*`），终点为落点，
  代价为 `delay`；`allowed_items` 不是 `None` 时按传入集合过滤物品边（空集合表示无旅行物品可用）
- 场景内路线生成路线边：方向为声明的 `from → to`，代价为路线 `time`，MUST NOT 默认可逆
- 显式写 `to` 的传送条目生成传送边：起点为同键传送圈锚点，终点为 `to`，代价为传送 `time`；
  `reach` 枢纽声明与无 `to` 的 click 条目 MUST NOT 作为可执行寻路边
- 搜索结果第一排序键 MUST 为总耗时，第二排序键 MUST 为边数；目的地为区域时，到达该区域覆盖的任一状态即成功

系统 SHALL 提供 `SceneNavigator.travel_to(destination, start="ingame.*")` 统一执行入口：任务只声明目的地，
不再维护 `steps` 清单；执行时按背包中可解析快捷键的旅行物品过滤物品边。`travel_to` 自行准备并绑定 war3
窗口；若调用方已处于绑定上下文，则 MUST 使用 `travel_to_in_current_binding` 复用同一寻路执行能力，不得嵌套绑定。

#### Scenario: 森之城鱼点自动成路
- **WHEN** 从 `ingame.*` 寻路到 `forest_city.fishing_spot`，背包可用 `forest_entrance_scroll`
- **THEN** 路径依次为 `forest_entrance_scroll` 物品边、`menethil.forest_waygate` 路线边、
  `menethil.forest_waygate` 传送边、`forest_city.fishing_spot` 路线边

#### Scenario: 区域目的地提前达成
- **WHEN** 从 `forest_city.menethil_waygate` 寻路到 `forest_city.*`
- **THEN** 返回空路径，执行侧不准备窗口也不绑定窗口

#### Scenario: 背包缺少可用旅行物品
- **WHEN** 从 `ingame.*` 寻路到 `forest_city.*`，但背包没有可用 `forest_entrance_scroll`
- **THEN** 寻路报错，提示当前闭包、路线/传送边或可用旅行物品无法组成可达路径，且不触碰窗口

#### Scenario: 进入皇宫复用导航图
- **WHEN** 无尽任务已绑定 war3 窗口后进入皇宫
- **THEN** 系统按 `ingame.* → palace.menethil_waygate` 自动寻路执行，当前拓扑为
  `menethil_scroll` → `menethil.palace_waygate` 路线 → `menethil.palace_waygate` 传送边，
  且不嵌套绑定窗口

### Requirement: 接近走段（区域起点路线）

场景内路线的 `from` SHALL 允许 `<本场景>.*` 区域起点，表示"场景内任意位置 → `to` 锚点"
的接近走段（业务导航用，如卷轴落地→复活石）；其他场景/层级的区域起点 MUST 报错。
`walk_mode`/`time` 是边属性（MUST NOT 写在锚点上）。任务积木内部的接/交走段 MUST 写在
任务自身配置（`points` / `npc_walk_*`），MUST NOT 在场景文件重复定义。
消费方通过 `scene_anchor_view`（锚点位置 + 接近路线参数合并视图）读取走路参数；
路线内 `npc` 点的 `walk_mode`/`time` MUST 取路线级值。

#### Scenario: 区域起点合并视图
- **WHEN** `forest_city` 声明 `anchors.diana` 与
  `edges.routes.x = {from = "forest_city.*", to = "forest_city.diana", walk_mode = 2, time = 5}`
- **THEN** `scene_anchor_view(scenes.forest_city, "diana")` 返回合并视图，
  `walk_mode`/`time` 与锚点位置字段都可读；`routes_from("forest_city.diana")` 命中该路线

#### Scenario: 他场景区域起点
- **WHEN** `forest_city` 的路线写 `from = "ingame.*"`
- **THEN** 构建注册表报错，提示 from 须为本场景锚点或 `forest_city.*`

### Requirement: 会话边

系统 SHALL 支持在 `war3.jiubing2.edges.session.<id>` 声明层间单向边（显式 `from`/`to`，
可为裸层级/区域/锚点，`time` 必填），用于进出游戏等跨层过渡：`enter_game`
（`kk_room` → `tavern.spawn`，执行含读图+选英雄）与 `leave_game`（`ingame.*` →
`kk_room`）。闭包外端点按延迟校验处理。

#### Scenario: 会话边入图
- **WHEN** 声明 `enter_game`（kk_room → tavern.spawn）与 `leave_game`（ingame.* → kk_room）
- **THEN** 路线图包含 `L_kk_room -->|进游戏| A_tavern_spawn` 与 `W_ingame -->|退游戏| L_kk_room`
  两条单向实线边

### Requirement: 占位数据标记

系统 SHALL 把任意配置表（含内联表、路线点、物品条目）中的 `todo` 字段识别为占位标记：
`todo = true` 表示整条数据都是占位；`todo = ["字段名", ...]` 表示列出的字段是占位。
系统 SHALL 能列出某个配置闭包内的全部占位（点路径 + 占位字段），列表元素在路径中 MUST 优先以其
`key`、其次 `id` 标识，都没有时才用下标；并能按实体（物品 key、路线引用）查询该实体用到的占位。
注册表 MUST NOT 因占位拒绝查询。命令行 `python -m GameBot.config todos <配置名>` MUST 输出该闭包的
占位清单，没有占位时输出"无占位"并以 0 退出。`todo` 字段 MUST NOT 改变现有消费方读取其他字段的行为。

#### Scenario: 物品冷却占位
- **WHEN** 物品 `menethil_scroll` 写 `cd = 30, todo = ["cd"]`
- **THEN** 按物品查询占位返回 `cd`，`cd` 仍读到 30，占位路径为 `war3.jiubing2.items[menethil_scroll]`

#### Scenario: 路线点占位
- **WHEN** 某路线的一个点带 `todo = true`，查询该路线的占位
- **THEN** 返回该点及对应点路径；查询该路线本身仍成功

#### Scenario: CLI 列出占位
- **WHEN** 运行 `python -m GameBot.config todos war3.jiubing2.tasks.festival.ingame_special`
- **THEN** 输出包含闭包内各物品 cd 占位的点路径，进程以 0 退出

### Requirement: 只有新增占位标 todo

系统 SHALL 只对本次新增的未实测数据（物品 `cd` 的估计值）标 `todo`；有意取值（鱼竿、拾取的 `cd = 0`）
MUST NOT 标 `todo`；现有用 `# TODO` 注释标出的数据 MUST 保持原注释和原值，不转换为 `todo` 标记。

#### Scenario: 迁入的鱼点不算占位
- **WHEN** 原 `ingame_special.fishing_spot` 迁入路线 `forest_city.fishing_spot`
- **THEN** 该路线的点不带 `todo`，原 `# TODO` 注释随数据一起迁过去

### Requirement: 局内特殊任务自动寻路到鱼点

系统 SHALL 让局内特殊任务在钓鱼前按所选钓鱼点的 `destination` 自动寻路，不再读取任务配置中的
`fishing_spot` 段或旅行 `steps`；钓鱼点方案只保留 `key`/`label`/`destination`。任务 MUST 在构造时
构建注册表，并按当前背包可执行的旅行物品预检 `ingame.* → destination` 路径，路径不可用或配置错误时
在声望流程开始前报错终止。前提：war3 窗口已由 `claim_window` 认领（PID 过滤与 per-hwnd 命名互斥锁已生效），
导航只在该已认领窗口的绑定上下文中执行。

#### Scenario: 声望结束后去钓鱼
- **WHEN** 局内特殊任务在 `enable_reputation` 与 `enable_fishing` 都开启时完成每日声望
- **THEN** 任务按所选钓鱼点 `destination` 自动寻路到鱼点，再开始钓鱼循环

#### Scenario: 路径不可用时提前终止
- **WHEN** 任务配置闭包中所选钓鱼点目的地不可达（缺少路线/传送边或旅行物品）
- **THEN** 任务在构造阶段报错终止，不执行每日声望

#### Scenario: 多开变体走自动路径
- **WHEN** 两个 `ingame_special_<玩家名>` 变体同时运行，各自完成认领
- **THEN** 每个实例只在自己认领的 war3 窗口上执行导航路径，不操作另一实例的窗口

### Requirement: 外部接口兼容

系统 SHALL 保持数字 `item_id` 作为 `hero.inventory`、web 接口、`user_configs.json` 的持久化标识，
web 物品列表接口的返回字段 MUST 保持兼容（可以新增 `key` 等字段，不能删改现有字段）。exe 用户配置按物品名
写的 inventory MUST 继续正常解析。

#### Scenario: web 读写物品栏
- **WHEN** web 前端读取英雄默认物品栏并保存修改
- **THEN** 请求与响应里的物品仍以数字 `item_id` 表示，`-1` 仍表示空格

#### Scenario: exe 用户配置
- **WHEN** exe 用户配置 `inventory` 写 `{slot = 2, item = "米奈希尔传送卷轴"}`
- **THEN** 用户覆盖后补解析得到 `item_id = 4`
