# Design

## Context

当前钓鱼规划入口的实际串行顺序是：入口模块导入 → `config.load_task(TASK_NAME)` → `run_with_float_window` 5s 倒计时 → 倒计时结束后才构造 `LocalInferenceClient` 与 `FishingPlanningTask`（构造时启动 dm_bridge）→ `build_plan()` 首次 `EntityRegistry.load_all()` → 认领/绑窗/执行。

已复核的关键事实：

- `run_with_float_window` 的任务线程先等 `countdown_active` 结束，再调用 `task_func`，所以倒计时期间完全没有初始化工作。
- `FishingPlanningTask.__init__` 中 `create_dm_client()` 只是启动主环境到 dm_bridge 的 RPC 客户端，不触碰游戏窗口；`build_plan()`/`EntityRegistry.load_all()` 也是纯内存与配置读取。
- `EntityRegistry.load_all()` 首次实测约 6.1s：20 个 scenes YAML 被解析 840 次，其中 820 次重复，解析耗时约 5.84s；根因是每次 `validate_planning_config` 都通过 `_factory_anchor_refs()`/`_factory_anchor_tags()` 直接 `load_yaml` 扫描出厂场景。连续第二次 `load_all` 因 `Config.load_task` 闭包缓存只需毫秒级，说明瓶颈集中在首次重复解析。
- 入口 warm cache 下直接 import 约 0.32s，其中 `planning.executor` 累计约 0.17s，推理链条（numpy/PIL 等）约 0.13s；冷启动实测更大，先把重 import 移入倒计时并行窗口，再做测量驱动的小裁剪。

约束：主环境 `.venv` 只做编排、配置、规划与推理；大漠 COM 只在 `.venv-dm` 32位子进程。war3 输入/截图仍须处于既有 `bind_window` 上下文与 WGC 约束内。本变更不新增 KK 窗口操作，因此不新增 `force_refresh_layered` 时机；若未来引入 KK 侧 OCR/输入，仍必须先按 KK Layered 规则刷新。

## Goals / Non-Goals

**Goals:**

- 用一个明确的“启动准备/窗口操作”屏障，把窗口无关初始化隐藏到 5s 倒计时内
- 首次 `EntityRegistry.load_all()` 从秒级重复解析降到百毫秒级或更低量级
- 保留现有 countdown 安全语义、窗口认领协议、多开隔离与 dm_bridge 双环境边界
- 用统一启动计时日志验证 launch → 步骤1 `use_item` 的 7s 目标

**Non-Goals:**

- 不缩短、跳过或配置化移除现有 5s 倒计时
- 不提前执行窗口认领、`prepare_game_window`、`bind_window`、`center_hero`、截图/OCR 或输入注入
- 不改变规划结果、任务语义、窗口归属判定、PID 过滤或命名互斥锁协议
- 不重构全部任务入口；通用机制先服务钓鱼规划，其他任务保持现状
- 不引入新的 `.venv-dm` 依赖，不把 OCR/AI/Web 依赖安装进桥接环境

## Decisions

### D1：倒计时并行采用“单个预热线程 + 完成屏障”，不做多任务并发池

在 `run_with_float_window` 增加可选 `warmup_func` / `warmup_cleanup` 参数。只要传入 warmup，浮窗启动时立即创建 warmup 线程；任务线程仍等待倒计时结束，然后等待 warmup 完成并接收其结果。

warmup 内按顺序执行：

```text
延迟导入重模块
→ 加载完整任务配置闭包（浮窗启动前只读取 base.float_window）
→ 构造 LocalInferenceClient（纯配置，不加载模型）
→ 构造 FishingPlanningTask（内部创建 DmBridgeClient，等待 dm_bridge ready）
→ EntityRegistry.load_all + 候选计划生成
→ 返回 PreparedStartup(task, plan, facts)
```

选择单个预热线程而不是并行 dm/config/model 三个线程的原因：YAML 缓存落地后这些工作合计预计约 1s 左右，已能完整藏进 5s 倒计时；单线程可以避免 `Config` 单例缓存、Python import lock、dm 客户端归属等额外并发复杂度。这里的“并行化”目标是与倒计时并行，而不是强行让各初始化子项互相并行。

备选方案：完全不改浮窗 API，在钓鱼入口调用 `run_with_float_window` 前手工启动线程。放弃，因为停止/关闭浮窗时无法可靠清理 dm_bridge，而且其他任务后续无法复用同一安全语义。

### D2：窗口操作屏障保持硬边界

`warmup_func` 的契约写死为“不得触碰窗口”。倒计时结束且 warmup 成功后才进入现有窗口路径：

```text
倒计时完成 + warmup 完成
→ prepare_game_window（认领/尺寸对齐）
→ bind_window 上下文
→ 构建能力处理器 / OCR 按需预热
→ center_hero
→ PlanExecutionLoop 执行步骤
```

倒计时期间允许启动 dm_bridge 子进程，因为它只是进程间通信准备，不绑定窗口、不截图、不输入。若用户在倒计时期间停止或 warmup 失败，任务不得进入上述窗口路径；已创建的 dm 客户端通过 `warmup_cleanup` 或 `DmBridgeClient.close()` 关闭，避免孤儿桥接进程。

`bind_window` 上下文边界不变：所有 war3 键鼠输入与大漠窗口操作仍在上下文内执行；WGC 截图约束不变。KK 窗口不在本变更链路上，不新增 `force_refresh_layered` 调用。

### D3：钓鱼执行器显式分离“准备”和“运行”

`FishingPlanningTask` 增加准备阶段接口，产出包含 `plan` 与 `facts` 的不可变准备结果；`run()` 接受可选准备结果：

- 无准备结果时保持兼容，按现有串行路径自行准备
- 有准备结果时不重复 `build_plan()` / `EntityRegistry.load_all()`

保留 `build_plan()` 的现有公开行为以兼容离线测试与 CLI，但内部共享同一份 facts 构建逻辑，避免“规划一份 facts、执行另一份 facts”的语义漂移。

### D4：YAML 缓存做在 `load_yaml` 层，缓存原始 YAML 而不是合并结果

`load_yaml(path)` 增加线程安全的进程内缓存：

- 键：规范化后的文件路径
- 失效指纹：`mtime_ns + size`
- 命中时返回深拷贝；首次写入缓存时也保存独立拷贝，避免调用方就地修改污染缓存
- 文件变化后重新解析并替换缓存
- 缓存只保存 YAML 原文解析结果，不保存用户补丁、账号、方案或任务合并闭包

选择 `mtime_ns + size` 而不是永久缓存，是为了兼容配置 UI/工具在同一进程内写文件后的新鲜度。选择深拷贝而不是共享对象，是因为现有调用方（如 `this` 简写展开）会就地修改返回 dict。实测典型场景 YAML 解析约 6.3ms、深拷贝约 0.06ms，拷贝策略仍能把重复读取成本降低约两个数量级。

备选方案：只在 `Config._load_file` 层缓存。放弃，因为该层已有按配置名缓存，却无法覆盖 `planning_schema`、路线工具等直接读取 YAML 的路径；问题根因正发生在直接 `load_yaml` 层。

### D5：锚点目录校验合并扫描并复用 YAML 缓存

把 `_factory_anchor_refs()` 与 `_factory_anchor_tags()` 的双遍扫描合并为一个出厂锚点目录构建步骤：一次遍历 scenes 文件，同时产出锚点引用集合与标签集合。每次文件读取走 D4 的 `load_yaml` 缓存，因此同一进程内重复校验只付深拷贝/统计成本，不再重复 ruamel 解析。

不额外做跨任务永久 catalog 缓存：场景目录可能由配置 UI 或用户编辑，永久 catalog 的失效条件复杂；在 YAML 缓存后剩余成本已经足够低，没必要引入新正确性风险。

### D6：import 优化先做“延迟到 warmup”，不做大规模模块搬迁

钓鱼入口不再在模块顶层导入 `FishingPlanningTask` / `LocalInferenceClient`；它们连同 `planning.executor`、旧 `FishingTask`、numpy/PIL 等重依赖在 warmup 线程内首次导入。这样导入成本与倒计时重叠，同时浮窗能更快出现。

只有在计时日志证明 warmup 或冷启动仍超标时，才继续做小步懒加载裁剪，优先候选：

1. `runner/business/base.py` 将 `get_inference_client` 延迟到 OCR 方法内
2. `inference/__init__.py` 改为懒导出，避免 import 包即拉入 `LocalInferenceClient`
3. `planning/jiubing2/abilities/fishing.py` 延迟导入旧 `FishingTask`

不做大范围循环依赖重组；目标是减少冷启动扇出，而不是重架构。

### D7：启动计时用统一打点器，launch 时间优先由 launcher 注入

新增轻量启动计时工具（纯主环境，无新依赖）：

- 任务入口尽早创建 trace，记录 `process_entry`（无 launcher 注入时以此近似）
- Web launcher 启动子进程时写入 wall-clock 环境变量（例如 `GAMEBOT_LAUNCH_TS`），子进程读取后作为 launch 零点；直接 CLI 启动时回退到入口模块时间
- 各阶段记录单调时钟耗时与 wall-clock 时间戳：`imports_done`、`config_loaded`、`warmup_started`、`dm_bridge_ready`、`facts_ready`、`plan_ready`、`countdown_done`、`prepare_window_done`、`bind_enter`、`first_game_action`
- 首个计划步骤执行前日志输出一次 startup summary，便于直接计算 launch → 步骤1 `use_item`

不引入性能监控服务或新依赖；日志就是验收与回归数据源。

### D8：主环境 ↔ dm_bridge 边界

```text
主环境 .venv（Python 3.12）
├─ Tkinter 主线程：浮窗、倒计时、停止键
├─ warmup 线程：重模块 import、YAML/世界模型/候选计划、创建 DmBridgeClient
└─ task 线程：倒计时+warmup 屏障后，复用同一 DmBridgeClient 做窗口操作
        │ stdin/stdout 行式 JSON RPC
        ▼
dm_bridge 子进程 .venv-dm（Python 3.8 32位）
└─ 唯一加载/调用 dm.dll COM 的环境
```

`DmBridgeClient` 创建发生在 warmup 线程，窗口 RPC 调用发生在 task 线程；客户端内部已有请求锁，且 warmup 完成屏障保证不存在构造与使用并发。COM 对象永不进入主环境。

### D9：实机瓶颈只削非安全关键开销，不动 countdown 与绑定模式

实机首轮 trace 显示 warmup 已成功藏入倒计时，剩余瓶颈集中在 countdown 前的完整任务闭包加载、窗口认领 RPC 枚举和后台绑定固定等待。最终采取三项最小修正：

1. 浮窗启动前只加载 `base` 获取 `base.float_window`；完整任务闭包移入 warmup。profile 激活后的账号浮窗 XY 仍由同一派生机制注入，标题仍按账号生成。
2. war3 候选窗口枚举改为本进程只读 Win32 `EnumWindows` 精确枚举；归属判定继续使用 PID/PPID、注册表与 per-hwnd 命名互斥锁，不改变多开认领协议。
3. 钓鱼规划任务级 `bind_delay` 从保守的 1.5s 调整为 0.5s，并在首步为旅行物品时跳过冗余 `center_hero`（物品执行器内部仍会确保英雄选中）。后台绑定的 display/mouse/keypad/public/mode 不变，5s countdown 不缩短。

这些修正只针对钓鱼规划启动路径；不推广修改其他任务的 `bind_delay`。

## Risks / Trade-offs

-  warmup 线程内发生 Python 重 import，可能与 Tkinter 主线程争用 GIL → 导入主要是少量一次性成本，且倒计时本身 5s；若实测卡顿再缩小顶层 import 或提前到进程启动前不可行时接受
- YAML 深拷贝缓存增加少量 CPU/内存 → 相比 ruamel 重复解析低约两个数量级；配置文件数量有限，内存可接受
- `mtime_ns + size` 在极端情况下可能遇到同尺寸同时间戳写穿 → Windows/NTFS 精度下概率低；测试辅助清理接口可用于确定性测试，配置写入场景仍以实际文件时间为准
- 通用 `run_with_float_window` API 增加 warmup 参数会带来误用风险（把窗口操作放进去） → 在 docstring、类型命名和测试中明确“窗口无关”契约，并用 mock 测试倒计时前零窗口调用
- 性能目标受机器冷启动、杀毒软件、磁盘状态影响 → 7s 验收限定“约定实机基准环境”；日志必须能暴露不达标阶段，而不是盲目继续堆优化
- 提前启动 dm_bridge 后用户又停止，可能出现短时无用子进程 → stop/关闭路径显式 close；`atexit` 仍作为兜底

## Migration Plan

1. 先落地 YAML 缓存与锚点校验复用，离线验证 `load_all` 解析次数和耗时；这是独立可回滚步骤
2. 再落地启动计时工具，拿到未并行化前的准确分项基线
3. 改造 `run_with_float_window` warmup 契约与钓鱼执行器准备/运行分离；用 mock 验证倒计时前无窗口操作、停止路径清理 dm
4. 调整钓鱼入口重 import 到 warmup；对比 importtime 与启动日志
5. 全量离线回归后，在用户确认实机环境时跑钓鱼规划基准；若未进 7s，按分阶段日志决定是否继续做 import 懒加载裁剪

回滚：每一步独立提交；YAML 缓存、warmup 编排、import 延迟均可单独 revert，不涉及数据库或配置数据迁移。

## Open Questions

无。7s 目标、倒计时安全边界和验证基准均已明确；剩余 import 裁剪幅度由实现中的实测数据决定，但不改变本设计或任务拆分。
