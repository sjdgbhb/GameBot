# 确定性规划层

> 源码位置：`src/GameBot/runner/planning/`

## 职责

确定性规划层把声明式目标、世界模型事实、当前状态和能力契约转换为候选计划，
并负责计划的执行编排与窗口生命周期。首个垂直切片是钓鱼规划模式。

包含三部分：
- **纯规划内核**（`model.py` / `abilities.py` / `planner.py` / `validator.py` / `review.py`）：
  目标、能力、状态、计划与离线审阅；不导入 dm/pywin32，不截图、不注入输入
- **执行层**（`executor.py`）：认领窗口、`prepare_game_window`、`bind_window`、
  浮窗/停止键接线、OCR 预热、逐步复核与执行
- **九种兵器2能力适配器**（`runner/planning/jiubing2/abilities/`）：
  单次钓鱼、移动导航边、使用旅行物品；只在已绑定上下文执行局内动作

## 对外能力

- 从 `war3.jiubing2.planning` 配置读取次数型目标、能力契约、执行默认值
- 根据 `EntityRegistry` 的世界模型事实补齐位置/物品前置，并按代价选择移动方案；
  鱼点等可复用位置类型通过锚点 `tags` 表达，目标/能力按标签自动发现具体锚点
- 通过 CLI 离线审阅候选计划：
  `uv run python -m GameBot.runner.planning review --position tavern.spawn`
- 通过新钓鱼入口执行计划：
  `uv run python -m GameBot.runner.tasks.war3.jiubing2.others.fishing_planning --profile <方案名或id>`
- 用户已手动在鱼点时可用 `--at-tag fishing_spot` 做语义化位置担保（不知道锚点 id 也可用），或用
  `--position <位置状态>` 精确注入锚点；无人值守/组合任务则使用 `execution.initial_position` 或由调用方注入的当前状态，
  规划器只在需要移动时使用旅行物品
- 逐步执行时每步复核停止键、目标进度、位置/物品/冷却前置和状态可信度

## 钓鱼垂直切片执行流

以“抛竿 50 次”为例，当前实际链路是：

1. **入口层**：`fishing_planning.py` 解析方案和可选 `--position` / `--at-tag` 启动位置担保，启动浮窗/停止键包装
2. **配置层**：合并钓鱼底层检测参数、物品栏、`war3.jiubing2.planning` 中的目标和能力契约
3. **状态层**：执行层建立当前实例的状态账本；优先使用 `--position` 精确锚点或 `--at-tag` 语义标签
   （记为用户输入高可信事实），其次使用调用方注入的位置，否则使用 `execution.initial_position`
4. **规划层**：读取目标 `fishing_cast_count`；发现 `fishing_cast_once` 能推进 `fishing.cast`，
   再检查“在鱼点 + 有鱼竿”前置；如果不在鱼点，则用世界模型搜索路线/传送卷轴/传送圈
5. **校验层**：执行前静态检查计划引用的位置、物品、风险字段和缺失事实
6. **执行层**：认领并绑定 war3 窗口，预热 OCR，然后逐步执行移动/物品/钓鱼步骤
7. **复核层**：每一步前重新检查停止键、目标进度、位置可信度、物品和冷却；目标完成后
   剩余步骤不再执行，前置失效或结果不确定则暂停并输出诊断

关键分工：规划器只决定“下一步该做什么”；执行层决定“能不能继续做”；能力只负责“做这一次动作”。

## 依赖关系

- **配置系统**：加载 `planning.yaml`、钓鱼任务闭包和物品栏派生结果
- **业务逻辑层**：`EntityRegistry` 提供世界模型事实；`War3Business` / `SceneNavigator`
  提供移动与物品使用原语；`FishingTask` 提供单次钓鱼底层动作
- **驱动层**：执行层创建并绑定大漠客户端；能力适配器不创建 dm
- **推理模块**：执行层统一预热 OCR；能力只消费注入的 OCR 客户端
- **UI层**：任务入口仍由 `run_with_float_window` 包装，浮窗和停止键不进入能力

## 关键约束

- 纯规划内核必须保持离线可测试：禁止导入 dm/pywin32 或触碰窗口
- 能力不拥有窗口生命周期：禁止认领窗口、调用 `prepare_game_window`、嵌套 `bind_window`
  或管理浮窗
- 执行层在每步前重新复核状态，不盲目信任计划生成时的前置快照
- 不确定执行结果会降低位置状态可信度；低于阈值时后续步骤暂停并提示重规划/人工处理
- 多开状态按 `target_player + 目标实例` 命名空间隔离，实例间不共享位置、背包、冷却和进度
- 大漠 COM 调用仍只经 dm_bridge；不在 `.venv-dm` 增加 Web/OCR/AI 依赖

## 配置约定

规划配置位于 `config/data/war3/jiubing2/planning.yaml`，合并后路径为
`war3.jiubing2.planning`：

- `goals`：声明式目标；首期仅支持 `type=count`。`params.spots` 是可选显式位置白名单，
  默认不限定具体位置
- `capabilities`：能力契约（`kind/requires/effects/cost/risk`）。位置前置可写具体锚点
  `at/any_of`，也可写 `requires.position.any_tag` 按锚点语义标签（如 `fishing_spot`）引用一类位置；
  规划器先经 `EntityRegistry` 展开标签，再生成候选位置
- `rules`：进度效果规则，供后续扩展与审计
- `execution`：默认目标、初始位置和前置复核最低可信度

钓鱼规划入口复用 `tasks/others/fishing.yaml` 的抛竿检测参数，但使用独立配置
`tasks/others/fishing_planning.yaml` 声明显示名和规划所需物品栏。

## 禁忌

- ❌ 不要在规划器/校验器/模型中导入 driver 或 pywin32
- ❌ 不要在能力适配器中创建 dm、绑定窗口或启动浮窗
- ❌ 不要把目标次数、鱼点坐标、物品快捷键等配置值硬编码进规划代码
- ❌ 不要用 todo/缺失事实参与规划；缺失项必须进入诊断
- ❌ 不要让新规划入口取代旧钓鱼入口；两者并行存在

## 关联文档

- [任务编排层](tasks.md) —— 旧任务入口与浮窗模式
- [业务逻辑层](business.md) —— 场景导航与实体注册表
- [配置系统](config.md) —— 配置继承与物品栏派生
- [钓鱼任务](../tasks/fishing.md) —— 旧钓鱼入口与钓鱼规划入口
