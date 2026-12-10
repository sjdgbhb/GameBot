# Spec Delta

## Purpose

为锚点补充语义标签，使能力和目标可以按位置类型查询事实，而不是在多个配置处重复写死具体锚点列表。首个用途是把鱼点建模为 `fishing_spot`。

## ADDED Requirements

### Requirement: 锚点语义标签

系统 SHALL 允许锚点声明 `tags` 字符串列表作为语义属性。标签 SHALL 使用 ASCII 小写下划线命名且同一锚点内不得重复。实体注册表 SHALL 提供按标签枚举具体位置以及判断某个具体位置是否带标签的只读查询能力。

#### Scenario: 鱼点标签可查询

- **WHEN** `forest_city.fishing_spot` 与 `menethil.fishing_spot` 锚点声明 `tags: [fishing_spot]`
- **THEN** 实体注册表按 `fishing_spot` 查询能返回这两个具体位置，且非鱼点锚点不会被误判为鱼点

#### Scenario: 非法标签被拒绝

- **WHEN** 锚点 `tags` 不是字符串列表、标签不是 ASCII 小写下划线或同一锚点内重复
- **THEN** 实体注册表构建失败并指出非法标签

### Requirement: 规划位置按标签解析

确定性规划能力 SHALL 能按锚点语义标签表达位置约束。能力可用 `requires.position.any_tag` 声明可执行位置；规划器 SHALL 通过实体注册表把标签解析为具体锚点后再参与路径搜索，执行层 SHALL 按当前位置是否携带该标签复核前置。

#### Scenario: 新增鱼点自动进入候选

- **WHEN** 世界模型中另一个可钓鱼锚点新增 `fishing_spot` 标签
- **THEN** 不修改钓鱼目标或能力配置，规划器也能把该锚点作为候选鱼点

#### Scenario: 当前位置按标签复核

- **WHEN** 即将执行 `fishing_cast_once` 且当前位置不携带 `fishing_spot` 标签
- **THEN** 执行层判定位置前置失效并暂停，而不是继续抛竿
