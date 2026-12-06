# Proposal

## Why

`extends` 目前同时承担分层覆盖、任务组合与共享数据引入三种职责；其中"为拿共享数据而继承整个命名空间"会把无关配置带进任务闭包，并被配置 UI、补丁校验等逻辑误判为任务相关配置，已造成死配置与误导性写入。现在需要在不推倒继承机制的前提下，把共享数据改回"实体 + 引用/派生"的边界，并先消除局内任务对 KK 平台配置的跨层依赖。

## What Changes

- 拆分 KK 配置：平台窗口/房间操作配置留在 `kk`；物品栏快捷键独立为 `kk.hotkeys` 实体配置，最终配置路径为 `kk.hotkeys.inventory_slots`。
- 修正 `tasks/` 下全部 17 个任务的 `extends`：只有任务代码实际构造/使用 `KKBusiness` 的任务才继承完整 `kk`；局内任务不再为了快捷键继承 `kk`。
- 调整快捷键派生：`hero.inventory_slots` 的默认来源从完整 `kk` 闭包解耦，改由 `kk.hotkeys` 引用/注入；消费方仍只读 `hero.inventory_slots`。
- 清理死配置与模板误导：移除局内任务无人读取的 `[kk] bind_mode`，更新 `python -m GameBot.config new` 生成的任务/变体模板提示。
- 修正配套链路：EXE 入口不再无条件加载/修补 `kk`；配置 UI 在闭包无 `kk` 时不暴露、不写入 `kk.bind_mode`；用户库补丁路径通过既有 path migrations 机制迁移。
- 增加防复发守卫：lint 校验绝对寻址段属主必须在任务闭包内；测试校验任务闭包是否含 `kk` 与任务模块是否使用 KK 业务模块保持一致。
- 将"继承还是引用"的判定规则写入配置系统文档与新增任务指南。
- **BREAKING**：快捷键配置路径从 `kk.inventory_slots` 迁移到 `kk.hotkeys.inventory_slots`；用户补丁经版本化路径迁移改写，旧路径不再作为有效配置点。

## Capabilities

### New Capabilities

- `config-composition`: 配置组合边界——`extends` 只用于分层覆盖、任务变体/编排；共享世界对象以实体引用或显式派生接入，任务闭包只包含任务实际消费的平台配置，并由 lint/测试/UI/补丁迁移共同维持一致性。

### Modified Capabilities

<!-- 无现有 capability 的需求文本需要修改；本次新增 config-composition。 -->

## Impact

- **影响环境**：主环境 `.venv`（配置引擎、任务配置、配置 UI、测试与 lint）；不修改大漠桥接 `.venv-dm`。
- **输入注入/截图约束**：不触碰大漠绑定、输入注入或截图实现，不改变"禁止 dx 截图、统一 WGC"约束；`bind_mode` 只涉及配置归属与 UI 写入边界。
- **受影响代码/数据**：`src/GameBot/config/data/kk*.toml`、`war3/jiubing2/tasks/**/*.toml`、`config/system/core.py`、`config/__main__.py`、`runner/exe_entry.py`、`config_ui/server.py`、前端 `store/mock.ts`、集成测试与配置文档。
- **运行时影响**：`endless`、`game_count` 仍保留完整 KK 平台配置；其他局内任务闭包不再包含完整 `kk`，但仍必须获得物品栏快捷键。
- **用户数据影响**：已有指向 `kk.inventory_slots` 的补丁需按版本迁移到 `kk.hotkeys.inventory_slots`；指向 `kk.bind_mode` 的补丁在闭包无 `kk` 的任务中应按现有失效机制显式暴露，不得静默删除。
- **回滚思路**：实现期间保留独立分支与逐任务小步提交；配置拆分可通过恢复 `kk.toml`/`kk/hotkeys.toml` 与任务 `extends` 回退，用户库补丁迁移依赖既有备份/失效保护机制，不直接删除补丁记录。
