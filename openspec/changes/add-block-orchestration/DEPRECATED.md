# DEPRECATED

> 状态：已废弃，不再实施
> 日期：2026-12-07

## 废弃原因

本变更原意图是“用户手写 blocks 有序列表，编排器按序执行”。该意图与 AI 自主规划任务模式冲突：新模式中用户声明事实、规则与目标，能力之间的衔接由规划层生成，不再把 blocks 序列作为终态。

用户在 `add-ai-planning-mode` 推进过程中明确裁决：废弃本变更并新建第一阶段实施变更，而不是原地改写本变更意图。

## 替代关系

- 替代实施变更：`add-deterministic-fishing-planning`（第一阶段/P2 钓鱼垂直切片）
- 总体规划变更：`add-ai-planning-mode`

## 处理约束

- 不再按本目录中的 proposal/spec/design/tasks 实施代码
- 不新增任务勾选，不进入 apply/archive 流程
- 目录保留仅用于追溯设计演化历史；如未来确认无保留价值，可由用户明确授权后删除
