# Design

## Context

`add-entity-registry`（进行中）建立了实体注册表：物品（key/cd/landing）、层级（kk_room/ingame）、场景、锚点、路线、位置状态解析与 `covers` 包含判定、`walk_points` 执行。当前 `ingame_special` 把"每日声望→走鱼点→钓鱼"硬编码为单任务流程。

**前提约束**：`entity-registry` 主 spec 未归档（仍是 add-entity-registry 的 delta），本变更不修改其 spec；下述"路线模型修订"全部归入 `add-entity-registry` 变更的实施范围，本变更只消费修订后的模型。实施顺序：先在 add-entity-registry 内完成模型修订并收尾，再做本变更。

**关键事实**：起点由用户保证、传送落点确定 → 位置追踪是**确定性记账**，不做感知/探测。森之城场景涵盖远古森林（不拆场景，4点/11点出口用到时再挂锚点）。

## Goals / Non-Goals

**Goals:**
- 编排配置文件 = 用户唯一入口：`start` + `blocks` + 参数覆盖，不写位置/路线/坐标
- 块间移动由规划器在路线图上自动生成并执行
- 装载期 fail-fast：起点/积木不可达、积木 requires 永远不可满足 → 启动报错
- 积木可移植：`requires` 可由参数推出（fishing.spot），换位置只改配置

**Non-Goals:**
- 位置探测/感知（英雄实际在哪不检测，靠记账链）
- 失败自动恢复（积木挂 → 终止 + 提示重摆）
- KK 大厅/房间界面编排、读图期/结算状态（仅 `ingame` 内）
- 更细的选路权重（危险度、避开拥挤入口等；v1 只做耗时最短路）
- 行内积木参数语法糖（`{block="fishing", max_times=150}`，后置）

## Decisions

### D1 三层数据分工

```
编排文件：跑哪些积木、什么顺序、参数覆盖、start 契约（不写位置细节）
积木配置：requires/results 契约 + 自身参数（spot/max_times/…）
场景文件：锚点、场景内路线、传送边（世界事实，与任务无关）
物品表  ：物品边（landing 自动成边）
```

### D2 图模型（修订后）

- **节点** = 位置状态（锚点 `scene.anchor` / 区域 `scene.*`、`layer.*` / 裸层级）
- **五类边**：
  | 边 | 来源 | from | to | 前置 |
  |---|---|---|---|---|
  | 场景内路线 | `[scene.toml] [this.edges.routes.<id>]` | 同场景锚点或 `<场景>.*`（区域起点=接近走段） | 同场景锚点 | 无 |
  | 传送边 | `[this.edges.teleport.<id>]`（踩圈 walk 大多双向，两端圈互指；click 右键传送单向） | 隐式 `scene.*`（接近段 = 走到同键锚点圈，walk_mode 在边上） | `to` 的对侧锚点 | `trigger`（walk/click）；click 可标 `needs`（如传送戒指） |
  | 物品边 | 物品表 `landing` | 隐式 `ingame.*` | landing 锚点 | 来源积木 inventory 持有 + cd 可用 |
  | 会话边 | `[this.edges.session.<id>]`（jiubing2，层间单向：进/退游戏） | 显式（kk_room / ingame.*） | 显式（出生点锚点 / kk_room） | 无 |
- 路径规划 = 在边上按**预估耗时**求最短路（Dijkstra）：边代价 = 路线/传送条目 `time`，物品边 = 使用时间；走圈+走路线通常远慢于卷轴，按边数会选错。执行 = 物品边按背包热键 / 传送边走圈 / 路线边 `walk_points`
- **可见性原则**：凡是存在的路线一律在 `route-graph.mmd` 上显式绘成边（含 `.*` 起点的
  接近边、物品边的前置标签），不做隐性连通——用户看图即可知道"能去哪、怎么去"
- **样式与方向**：物品边虚线（有前置：持有+cd 就绪）、路线/传送边实线；卷轴边、
  右键裂隙/复活石技能传送边单向，传送圈边按两端 `to` 互指情况单向或双向，路线默认双向；
  标签简洁 = 种类+耗时（`传送圈 ~2s`/`M+左键 ~5s`/`米奈希尔传送卷轴 ~4s cd32s`）

### D3 路线模型修订（在 add-entity-registry 内实施）

- 路线 `from`/`to` 强制同场景；跨场景移动一律拆成"路线→传送边→路线"由规划器拼接（废止 `menethil.routes.forest_city_diana` 式胖路线）
- `points` 可选：缺省 = 直接走到 `to`，用 `to` 锚点的接近数据；多点才显式写
- `time`/`walk_mode` 上移到路线级（"这段怎么走、走多久"是腿的属性）；`npcs.*` 的 `time`/`walk_mode` 退役
- 锚点可带 `mini_coords`/`coords`/`walk_offset`（"在哪、站哪"）；**`npcs.<id>` 自动注册为锚点**（不再在 anchors 里双写），纯位置锚点才需声明
- 锚点判据：被 `from`/`to`/`requires`/`results`/`landing`/系统位置引用的才注册；传送圈本身不注册，其**出口侧落点**注册并按目的地命名 `*_waygate`（menethil 的 palace_waygate/forest_waygate 同约定）
- 改名：`menethil.landing` → `menethil.resurrection_stone`（复活石附近，物品表 landing 引用同步）
- 数据增量：`forest_city` 新增锚点 `menethil_waygate`（森之城传送圈，mini_coords=[260,993] coords=[1326,280]，实测值）；`menethil.teleport.forest_waygate` 加 `to = "forest_city.menethil_waygate"`；`forest_city.routes.diana`（from=menethil_waygate, to=diana, time=5, walk_mode=2，无 points）；`blackstone_city` 补 `stigmata` 锚点（升级圣痕积木的 requires 引用）
- 牵连：`npcs.*.time`/`walk_mode` 退役后，直接读它们的现有任务（daily_reputation/upgrade_stigmata 走位）须改走路线机制

### D4 积木契约

- `requires`：进入本积木**能直接干活**的精确位置状态（如 `forest_city.diana` = 已在
  狄安娜旁可直接接任务，而非 `forest_city.*`）；字面量（`forest_daily` 恒为
  `forest_city.diana`）或由参数推出（fishing 的 `requires = spot`，`spot` 默认
  `forest_city.fishing_spot`，可经绝对寻址覆盖换钓点）
- `results`：结束位置，积木作者如实声明（写错则后续 covers 全错，编排器盲信）
- **过渡型积木 = 边的执行者**：当积木的 `requires`/`results` 恰为某条边的两端时，
  该积木即这条边的执行体——`enter_game` 会话边的执行积木是"进游戏"
  （开图→读图→选英雄（读档/圣痕/卡片/技能）→落地出生点，requires=kk_room、
  results=tavern.spawn）；click 传送边的执行积木是"点NPC→点技能格"流程
  （如复活石技能传送）；普通积木的 requires==results（原地干活）
- **可达性按"来源积木持有物品"参数化**：物品边可用不看全局清单，而看**离开的那个积木**
  自身 `[hero].inventory` 的声明——如 `局内无尽` 的 inventory 配了米奈希尔传送卷轴，
  则该积木经卷轴边可达复活石，否则不可达（带了不影响运行 ≠ 可达，编排不能赌用户多带）；
  `start → 首积木` 的衔接段看**首积木**的 inventory（初始物品就是首积木的物品配置，
  编排文件不再单独声明物品）。`多局无尽` 的 `results` 在 `kk_room` 时，其后只可接
  `leave_game`/`enter_game` 会话边衔接（退游戏→进游戏=开新一局），不可直接衔接局内积木
- 积木无窗口/进程生命周期：不认领窗口、不建 dm、不管浮窗停止键

### D5 编排配置文件

```toml
extends = ["war3.jiubing2.tasks.reputation.forest_daily",
           "war3.jiubing2.tasks.others.fishing"]
[this]
name = "森之城声望+钓鱼"
start = "ingame.*"                        # 用户保证的初始位置
blocks = ["forest_daily", "fishing"]      # 有序执行，块间自动插移动
[war3.jiubing2.tasks.others.fishing]
max_times = 150                           # 沿用绝对寻址覆盖
```

编排文件不单独声明物品：初始物品 = 首积木自己的 `[hero].inventory`（各积木携带的物品
本来就不同）；衔接段物品边的可用性按**来源积木**的 inventory 判定（见 D4）。

变体沿用 `_玩家名` + `target_player` + `bind_mode="background"`。blocks 引用形式（短名映射表 vs 全配置名）实现期定，倾向短名+注册表。

### D6 执行语义

```
装载：load_task(编排名) → 解析 blocks → 各积木 requires/results
校验：起点可达性 + 每步 requires 静态可达（纯图连通，不依赖背包）
运行：认领窗口 → set_client_size → bind_window（一次，全程共享）
循环：covers(requires, 记账) ? 跑积木 : 耗时最短路 → walk_points/用卷轴/走圈 → 再验 → 跑积木
      记账 = 积木.results
失败：任何一步失败 → 终止，报"请将英雄放到 <最后已知位置>重跑"（记账作废，不自动恢复）
```

### D7 旧任务入口

任务脚本积木化后，旧入口（`python -m ...ingame_special ingame_special_善木木` 等）保留为薄封装，等价于单积木编排，保证既有使用习惯与 exe 打包入口不破。

### D8 编排前可发现性（让用户提前知道，而非编排后报错）

- **一张图**：`route-graph.mmd` 即"积木地图"——锚点/全部五类边（含物品边前置标签
  "需持有+cd"）之外，积木也画成节点，以 `requires`/`results` 绑定到出入口锚点；
  过渡型积木标在其执行的边上（如 enter_game 边标"进游戏积木：读图+选英雄"）；
  用户打开图即可看出"积木 A 之后能接什么"。不另做 blocks-graph（同一目的同一产物）
- **一条命令**：注册表 `path <from> <to>`（含 `available=<物品key,...>` 参数）输出
  拼接路径与每段耗时/前置，写编排时随查随用；路径规划器复用同一实现
- **装载期校验兜底**：相邻积木 `exit → entry` 不可达时启动即报错，报错信息
  **附带可达路径建议**（如"若携带米奈希尔卷轴可走 卷轴边→传送边→路线"），
  错误本身也教学；`kk_room` 等无出边层级结束的积木序列在装载期即拒绝

## Risks / Trade-offs

- **记账脱钩**：怪把英雄打跑、积木中途失败 → 记账与实际不符。策略：终止+提示重摆（用户已确认可接受）；自愈属后续。
- **results 靠作者自觉**：契约写错编排器盲信 → 文档明确责任，校验只能靠单测覆盖已知积木。
- **选到非预期入口**：耗时最短路可能仍选中慢/危险的入口（time 估计不准时）；后续可加危险度权重或黑名单。
- **米奈希尔两片区域相距很远**：复活石主城区与远古森林外围同属 menethil 场景，`menethil.*` 的边在技术上全域可用但走段耗时极长——靠耗时选路自然倾向卷轴；若以后外围活动变多可考虑拆场景。
- **积木化改造面**：现有任务都带认领/dm/浮窗生命周期，剥离需逐任务梳理；先做 reputation(forest) + fishing 两个积木跑通链路，其余任务后续批次迁移。

## Open Questions

- blocks 引用：短名（需积木注册表）还是全配置名（零新机制）
- 编排文件在 `tasks/` 下的目录归属（如 `tasks/orchestration/`）
- `resurrection_stone` 锚点坐标待实测补充（scroll 落点）
