# Proposal

## Why

原子任务原先按“尝试次数”执行，接取/提交依赖屏幕提示与行数粗略判断，失败会消耗次数；遗留未完成任务的策略是放弃重接，且冷却计时起点与实际杀怪起点不一致。用户已明确原子任务公共规则：同一任务必须按怪物刷新间隔执行，接取和提交都必须用 `-rw` 按任务名验证，已接取任务应继续完成而不是放弃重接。

## What Changes

- **BREAKING**：原子任务循环改为按 `-rw` 确认的成功提交次数达标结束；失败尝试不再计入目标次数。
- **BREAKING**：移除“放弃遗留任务后重接”的行为；已接取但未完成的任务继续完成。
- 怪物刷新秒数下沉为九兵公共规则 `war3.jiubing2.respawn_time`（normal/elite/boss）；原子任务只声明 `respawn_type`，计时起点为路线首杀点。
- 路线点新增公共语义 `first_kill = true`；它是路线定义属性，仅会重复击杀同一批怪物的路线需要，参与原子计时的路线必须且只能有一个首杀点。
- `-rw` 任务弹窗成为接取、进行中、目标完成未提交、提交成功判定的权威来源；不再用 OCR 屏幕提示文本“已接取/已领取”判断接取成功，任务行消失才算提交成功。
- 个人成就不再拥有独立 `personal` 路线实体；`personal.toml` 用 `route_segments` 显式声明路线引用、执行顺序和任务映射，脚本只消费配置。
- 配置 UI 的执行路线编辑器暴露“首杀点”开关，避免用户路线无法表达原子任务必需标记。

## Capabilities

### New Capabilities

- `atomic-task-rules`: 原子任务接取、继续完成、执行间隔、路线首杀点、`-rw` 验证与多原子编排计数规则。

### Modified Capabilities

（无；现有已归档 specs 不包含原子任务行为能力。）

## Impact

- **运行层**：`runner/tasks/war3/jiubing2/atomic/`、`runner/tasks/war3/jiubing2/base.py`、`route_composition.py`。
- **配置**：九兵公共 `respawn_time` 表、原子任务 TOML 的 `respawn_type`、执行路线 TOML 的 `first_kill`、个人成就 `route_segments`；删除 `personal`/`snake_egg` 路线实体副本。
- **配置系统**：原子任务路线注入时强制校验唯一 `first_kill`。
- **配置 UI**：执行路线编辑器支持首杀点标记；快照同步。
- **环境**：仅主环境 `.venv` 的业务逻辑、配置解析与配置 UI 受影响；不修改 `.venv-dm`、dm_bridge、大漠绑定、WGC 截图或窗口认领协议。
- **输入/截图边界**：仍走既有 `bind_window` 上下文、dm_bridge 输入注入与后台 OCR 截图链路；本变更不引入新的截图方式，也不触碰“禁止 dx 截图”约束。
- **回滚思路**：代码与系统 TOML 可通过 git 分支整体回退；用户路线若在 SQLite 中已手工设置 `first_kill`，该额外键对旧运行层无害。
