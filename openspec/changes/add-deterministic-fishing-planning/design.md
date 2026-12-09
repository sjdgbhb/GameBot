# Design

## Context

本变更是 `add-ai-planning-mode` 的第一阶段/P2 实施切片，并替代已废弃的 `add-block-orchestration`。它依赖 `converge-world-model` 提供的锚点与移动事实，但为了保持变更可并行规划，本文只消费世界模型接口，不在这里实现世界模型迁移。

现有 `SceneNavigator` 已能按导航图执行移动，`FishingTask` 已有钓鱼业务逻辑，`AtomicLoopTask` 体系证明窗口生命周期目前混在任务脚本中。首期要把“规划/执行/能力”拆开，而不是复制现有任务流程。

## Goals / Non-Goals

**Goals:**

- 建立可离线测试的规划领域模型、能力注册表、确定性规划器和校验器
- 建立执行层骨架，统一窗口生命周期并逐步复核
- 抽取 `fishing_cast_once` 原子能力，跑通钓鱼垂直切片
- 提供 CLI 离线候选计划审阅入口

**Non-Goals:**

- 不实现高危批准范围、复位式重规划、计划保存复用（P3）
- 不实现 LLM 接入
- 不实现位置识别主动感知
- 不迁移全部任务，只保留旧入口并新增钓鱼规划入口

## Decisions

### D1：模块边界

建议新增主环境模块：

```text
runner/planning/
  model.py        # 目标/事实/能力/状态/计划/结果 dataclass
  abilities.py    # 能力注册表与契约校验
  planner.py      # 确定性规划器
  validator.py    # 计划校验与无解诊断
  executor.py     # 执行循环与窗口生命周期
  explain.py      # 结构化解释日志
runner/planning/jiubing2/
  abilities/fishing.py
  abilities/movement.py
  abilities/items.py
```

规划器、校验器、模型不导入 dm/pywin32；执行层和业务适配器才可接触 driver API。

### D2：配置形态

新增 YAML 配置命名空间建议：

```yaml
planning:
  goals:
    fishing_cast_count:
      type: count
      key: fishing.cast
      target: 50
  capabilities:
    fishing_cast_once:
      kind: atomic
      requires:
        position:
          any_tag: fishing_spot
      effects: ...
      cost: ...
      risk: normal
```

具体路径以配置系统约定落地，任务参数仍用 `get_task_view` 读取，禁止硬编码。鱼点等可复用位置类型
不写成能力内的锚点列表：世界模型在锚点上声明 `tags: [fishing_spot]`，能力用 `requires.position.any_tag`
引用该语义类型，规划时由 `EntityRegistry` 展开为当前闭包内的具体锚点。目标默认直接使用能力位置前置的候选集；
只有需要少数指定位置白名单时，才使用既有 `params.spots` 进一步收窄。

目标 key 只作引用标识，不编码次数等业务值；次数由 `target` 表达。执行层接受显式当前位置输入：
用户已手动在鱼点时，调用方可注入该用户输入位置，计划不包含移动/旅行物品步骤；无人值守或组合任务
未提供当前位置时，使用配置的保守默认起点，并按世界模型补齐移动前置。旅行物品是移动资源，不是钓鱼
能力本身的硬前置。

### D3：次数型目标规划算法

首期不做通用 STRIPS。采用受限确定性算法：

1. 遍历能力效果，找到能推进目标计数的能力
2. 展开该能力前置（位置、物品）；位置标签先经世界模型解析为具体锚点
3. 位置前置用世界模型移动事实求最低代价路径；目标声明额外位置限制时先取交集
4. 物品前置检查背包/冷却状态；缺物品则诊断
5. 生成“移动前置 + 重复能力直到目标次数”的候选计划

该算法足以覆盖钓鱼切片，并为后续数值目标扩展保留接口。

### D4：候选计划不是死脚本

计划步骤带前置快照，但执行层每步前重新评估当前状态。若目标已达成则停止；若前置失效，本期只暂停并报告“需要重规划/人工处理”。自动复位式重规划属于 P3，不在本变更实现。

### D5：执行层窗口边界

执行层流程：

```text
load_task → 离线校验/生成候选计划 → 用户启动
→ 认领窗口/prepare_game_window → bind_window
→ OCR 预热/浮窗/停止键 → 逐步执行能力
```

能力实现只接收已建立上下文的业务对象，不调用 `prepare_game_window` 或 `bind_window`。KK 窗口不进入本切片；若后续参与，仍须在截图/OCR 前按既有规则 `force_refresh_layered`。

### D6：主环境 ↔ dm_bridge

规划与状态全部在主环境 `.venv`。能力执行通过现有 driver API 间接调用 dm_bridge；不新增 `.venv-dm` 依赖。截图统一 WGC，禁止 dx 截图。

### D7：钓鱼能力粒度

`fishing_cast_once` 表示一次完整抛竿/等待/收竿/结果观测。循环次数由执行层根据目标控制，不写死在能力内。这样进度、失败和不确定结果都能精确反映到状态。

## Migration Plan

1. 先实现纯数据模型、注册表、规划器和校验器，全部离线单测
2. 再实现执行层与能力适配器，使用 mock dm 测试调用顺序
3. 增加 CLI 离线审阅入口和新钓鱼规划入口
4. 用户确认实机环境后进行钓鱼切片验证
5. P3 在此基础上增加高危闸门、复位重规划和计划保存

回滚：新入口停用即可；旧钓鱼入口始终保留。

## Risks / Trade-offs

- 受限规划算法无法覆盖未来复杂目标 → 接口保持通用，复杂搜索后续替换实现
- 状态大多是记账值 → 每步前复核并把不确定结果降级，P3 再增加复位策略
- 钓鱼单次能力抽取可能漏掉现有隐式流程 → 以现有 `FishingTask` 为对照写 mock 单测和实机回归
- 世界模型 P1 尚未完成 → 规划器只依赖接口；集成前用当前 `EntityRegistry` 兼容适配

## Open Questions

- 候选计划 CLI 的具体输出格式（纯文本/JSON 双格式）可在实现时按 CLI 需要确定，不影响行为契约
