# Tasks

> **已废弃（2026-12-07）**：本变更不再实施，以下任务全部失效；不要勾选或 apply。废弃原因与替代关系见 [DEPRECATED.md](DEPRECATED.md)。
>
> 原前置说明：`add-entity-registry` 的路线模型修订（design.md D3）完成后本变更才可开工；
> 其修订任务记录在该变更的 tasks.md 中。

## 1. 积木契约

- [ ] 1.1 约定积木配置字段：`requires`/`results`（字面量或从参数如 `spot` 推出）的读取与解析（复用注册表 `state()` 解析），单测覆盖字面量与推出两种形态
- [ ] 1.2 约定 blocks 引用形式（短名+注册表 vs 全配置名，见 design Open Questions），实现积木名 → 任务配置的解析，非法名报错

## 2. 路径规划器

- [ ] 2.1 基于注册表构建统一边集：场景内路线 + teleport `to` 传送边 + 物品 `landing` 物品边；单测验证三类边产出
- [ ] 2.2 实现 `plan(from_state, required) -> 边序列`：按预估耗时最短路（Dijkstra；边代价 = 路线/传送条目 `time`、物品边 = 使用时间），终点须 `covers(required)`；物品边前置检查背包持有 + cd；单测覆盖 menethil.*→forest_city.fishing_spot 拼接与"卷轴优先于长走段"的选路
- [ ] 2.4 `route_graph`/`entity_registry` 生成统一"积木地图" `route-graph.mmd`：场景分 subgraph、全部四类边显式绘制（含 `.*` 接近边、物品边前置标签），积木节点以 requires/results 绑定出入口锚点；验证生成内容可被 mermaid 渲染
- [ ] 2.5 注册表 `path <from> <to> [available=物品key,...]` 子命令：输出拼接路径与各段耗时/前置（规划器同一实现）；单测覆盖卡米村→森之城鱼点、无尽→不可达场景两类用例
- [ ] 2.3 无路径时报错并给出建议落位与可达路径提示（列出 requires 各可达入口；若仅差物品持有则提示"携带 <物品> 可走 …"）；单测断言报错文案含起止状态

## 3. 编排器

- [ ] 3.1 新增编排器模块（`runner/orchestrator/`）：装载编排名 → 解析 start/blocks → 各积木契约；单元测试装载解析
- [ ] 3.2 装载期静态校验：起点可达 + 每步 requires 可达（纯图连通），任一失败在认领窗口/建 dm 前报错；单测断言零副作用 fail-fast
- [ ] 3.3 执行循环：认领 → set_client_size → bind_window → for 积木（covers 判定 → 规划 → walk_points/用卷轴/走圈 → 再验 → 积木 run → 记账 results）；mock 测试调用顺序
- [ ] 3.4 失败策略：任一失败终止并报"请将英雄放回 <最后已知位置>"；单测断言终止行为与提示
- [ ] 3.5 编排器命令行入口 `python -m GameBot.runner.orchestrator <编排名>`；含多开 target_player/bind_mode 处理（沿用认领体系）

## 4. 积木化改造（首批：森之城声望 + 钓鱼）

- [ ] 4.1 抽象积木 run 接口（纯局内逻辑，无窗口生命周期）；改造 fishing：新增 `spot`/`requires`/`results`，走位改走路线机制，保留 hook_coords 抛竿逻辑；单测验证契约
- [ ] 4.2 拆出森之城声望积木（迅猛野兽，requires/results = forest_city.diana），走位改走 `routes.diana`；`npcs.*.time`/`walk_mode` 退役的消费方同步改造
- [ ] 4.3 旧任务入口薄封装：等价单积木编排，行为不变；`ingame_special` 改由编排器执行"声望+钓鱼"等价序列；回归测试通过

## 5. 配置数据

- [ ] 5.1 新增编排文件样例 `tasks/orchestration/forest_reputation_fishing.toml`（start/blocks/inventory/参数覆盖）+ `_善木木` 变体；`config lint`/`dump` 验证
- [ ] 5.2 `entity_registry check` + `config todos` 全量通过，无新增占位

## 6. 验证与文档

- [ ] 6.1 `uv run python -m pytest` 全量通过；`ruff check src tests` 通过；`python -m GameBot.config lint` 无错误
- [ ] 6.2 docs：编排文件写法、积木契约字段、不可达报错语义；AGENTS.md 补"新任务优先写编排文件/积木契约"
- [ ] 6.3 实机回归（须用户确认环境）：森之城内起点跑 `forest_reputation_fishing`，验证自动走鱼点+抛竿；米奈希尔起点验证卷轴→传送圈→狄安娜→声望链路
