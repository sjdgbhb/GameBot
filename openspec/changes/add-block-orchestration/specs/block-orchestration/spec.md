# Spec Delta

## Purpose

积木与任务编排能力：任务配置声明位置契约（requires/results），用户通过编排配置文件组合积木序列，编排器统一持有窗口与位置记账，在实体注册表的路线图上自动规划并执行块间移动。

## ADDED Requirements

### Requirement: 积木位置契约

积木（任务配置）必须声明 `requires`（开跑所需位置状态——进入即能直接干活的精确位置，如 `forest_city.diana` = 已在狄安娜旁可直接接任务，而非 `forest_city.*`）与 `results`（结束位置状态）。`requires` 可为字面量或由积木自身配置参数推出（如 fishing 由 `spot` 锚点推出）。`results` 必须如实反映积木结束时英雄的位置。

#### Scenario: 字面量契约
- **WHEN** 积木配置 `[this] requires = "forest_city.diana"`
- **THEN** 编排器在调度该积木前校验当前位置状态 `covers("forest_city.diana")`

#### Scenario: 参数推出契约
- **WHEN** fishing 积木配置 `spot = "forest_city.fishing_spot"`
- **THEN** 其 `requires` 由 `spot` 推出为该锚点；编排文件覆盖 `spot` 后 requires 随动

### Requirement: 编排配置文件

编排配置文件是一种任务配置：`extends` 各积木配置继承参数；`[this]` 声明 `start`（用户保证的初始位置状态）与 `blocks`（积木名有序列表）；积木参数覆盖沿用绝对命名空间寻址；`_玩家名` 变体沿用 extends + `target_player` + 命名空间级 `bind_mode`。编排文件不得要求用户书写坐标/路线/锚点细节。

#### Scenario: 基本编排
- **WHEN** 编排文件 `blocks = ["forest_daily", "fishing"]`，`start = "ingame.*"`
- **THEN** 编排器按序调度两积木，并在块间自动插入移动

#### Scenario: 参数覆盖
- **WHEN** 编排文件 `[war3.jiubing2.tasks.others.fishing] max_times = 150`
- **THEN** fishing 积木以 `max_times = 150` 运行

### Requirement: 编排器执行

编排器是唯一持窗者：认领窗口 → `set_client_size` → `bind_window`（一次，所有积木共享）→ 按序执行。位置追踪为确定性记账（`start` → 各边 `to` → 积木 `results`），不做感知探测。积木运行前 `covers(requires, 当前)` 满足则直接执行，否则规划路径执行后再校验。

#### Scenario: 位置已满足
- **WHEN** 当前记账位置覆盖积木 requires
- **THEN** 不插入移动，直接执行积木

#### Scenario: 需要移动
- **WHEN** 当前记账位置不覆盖积木 requires
- **THEN** 编排器在路线图上搜出边序列，执行后记账位置更新为路径终点，再验 covers 后执行积木

#### Scenario: 积木失败
- **WHEN** 任一积木或移动段执行失败
- **THEN** 任务终止并提示将英雄放回最后已知位置重跑（不自动恢复）

### Requirement: 路径规划

规划器在统一边上按预估耗时求最短路：场景内路线（from/to 同场景，代价=路线 `time`）、传送边（teleport 带 `to`，隐式 from = 场景 `.*`，代价=条目 `time`）、物品边（物品 `landing`，隐式 from = `ingame.*`，代价=使用时间）、走路边（edges.walk，隐式 from = 场景 `.*`）。**可达性是条件可达**：物品边仅当物品在**来源积木自身 `[hero].inventory`**（start→首积木段看首积木 inventory）且 cd 就绪时计入候选——未声明物品的边不可假设（如局内无尽积木未配卷轴，则不能经卷轴边离开）；`kk_room` 结束的积木只可经会话边（退/进游戏）衔接下一局局内积木。无路径时报错并给出建议落位与可达路径提示（如"携带 <物品> 可走 …"）。

#### Scenario: 多段拼接
- **WHEN** 当前 `menethil.*`，requires `forest_city.fishing_spot`，背包有森林入口卷轴
- **THEN** 规划出 卷轴边 → forest_waygate 传送边 → routes.fishing_spot 的序列

#### Scenario: 不可达
- **WHEN** 当前位置到 requires 无任何边路径（含物品边因背包缺卷轴而不可用）
- **THEN** 报错"无法从 <状态> 规划到 <requires>"并提示可放置位置

#### Scenario: 仅差物品的可达提示
- **WHEN** 无路径，但假设持有某物品（如米奈希尔卷轴）即存在路径
- **THEN** 报错附带提示"携带 <物品> 可走 <边序列>"，帮助用户修正编排或背包

### Requirement: 编排前可发现性

系统 SHALL 提供编排前的可达性可发现手段：①生成的 `route-graph.mmd` 须把全部四类边
（场景内路线/传送边/物品边/走路边，含 `.*` 接近边与物品边前置标签）显式绘制，
并把积木以 requires/results 绑定成图内节点；②须提供 `path <from> <to>` 查询命令，
输出拼接路径与每段耗时/前置。装载期相邻积木不可达时 MUST 报错并附可达路径建议。

#### Scenario: 图上没有隐性连通
- **WHEN** 用户打开 `route-graph.mmd`
- **THEN** 凡可用路线（传送圈、卷轴边、接近边）都以显式边呈现，物品边标注前置条件

#### Scenario: path 查询
- **WHEN** 执行 `path 卡米村 森之城.鱼点`
- **THEN** 输出 物品边→传送边→场景路线 的拼接序列与各段耗时

### Requirement: 装载期校验

编排器在产生副作用（认领/绑定/dm 子进程）前完成装载校验：起点可达、各积木 requires 在当前可达图内可规划（按声明物品的边可用性判定）、积木参数合法；任一不满足即启动即报错。

#### Scenario: 静态不可达
- **WHEN** `start = "kk_room"` 且首个积木 requires 在 `ingame` 内
- **THEN** 装载校验失败，任务不执行任何窗口操作

### Requirement: 积木接口与旧入口兼容

积木为纯局内逻辑单元（不含认领窗口/建 dm/浮窗生命周期），暴露统一 run 接口由编排器调用。既有任务入口保留为薄封装，等价于"单积木编排"，保证原命令行与 exe 打包入口行为不变。

#### Scenario: 旧入口等价
- **WHEN** 以旧命令启动 `ingame_special <变体>`
- **THEN** 行为等价于编排器执行其积木序列，窗口认领/绑定流程一致
