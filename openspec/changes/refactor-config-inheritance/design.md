# Design

## Context

当前配置管线位于 `config/system/core.py`：DFS 展开 `extends` → 合并 TOML → 应用用户补丁 → 解析路线引用 → 派生 `target_player`/浮窗偏移 → 从 `kk.inventory_slots` 派生 `hero.inventory_slots`。`kk.toml` 同时存放 KK 平台窗口/房间操作参数、绑定参数与 war3 物品栏快捷键，导致 17 个任务闭包全部携带完整 `kk`；但任务模块中只有 `endless.py` 与 `game_count.py` 直接使用 KK 平台业务。

已核实的配套事实：

- `kk.toml` 的 `inventory_slots` 是快捷键唯一出厂来源，`combat_helper.py` 只消费 `hero.inventory_slots`。
- `fishing`、`timed_quit`、`ingame_special`、`daily_reputation` 写了无人消费的 `[kk] bind_mode`；`endless` 与 `game_count` 的 `[kk] bind_mode` 是有效配置。
- `runner/exe_entry.py` 会对每个 exe 额外 `load_task("kk")`；打包脚本 `exe/build_all.py` 只复制 extends 闭包及显式种子配置。
- 配置 UI 后端 `_global_fields` 总是返回 `kk_bind_mode`，前端保存时把同一个运行模式同时写入 `war3_bind_mode` 与 `kk_bind_mode`。
- `config/store/path_migrations.py` 已有版本化补丁路径迁移器，但当前没有启动链路调用；`path_migrations.json` 为空。
- 仓库当前存在 `add-route-management` 的未提交改动，`core.py`、配置 UI、用户库文件均在脏工作区中；实现时必须基于现状小步修改，不得覆盖这些改动。

本变更只影响主环境 `.venv`。大漠桥接 `.venv-dm`、COM 调用边界、`bind_window` 上下文、WGC 截图与 KK Layered 刷新时机均不改变：主环境仍通过 dm_bridge 子进程执行大漠操作，本设计不新增跨环境调用，也不修改输入注入/截图实现。

## Goals / Non-Goals

**Goals:**

- 把 KK 平台操作配置与物品栏快捷键实体分离，并保持配置点路径除 `kk.inventory_slots` 外不变。
- 让任务闭包只在实际执行 KK 平台操作时包含完整 KK 平台配置。
- 让 `hero.inventory_slots` 的派生不依赖完整 KK 闭包，并让用户补丁可作用于快捷键默认实体。
- 让配置 UI、EXE 入口、lint、集成测试和用户补丁迁移遵循同一边界。
- 以文档固化“继承还是引用”的判定规则，防止新任务再次用 `extends` 拉入共享数据。

**Non-Goals:**

- 不拆 `jiubing2.toml`、英雄文件、`base.toml`、`war3.toml`，也不拆单张表内部键。
- 不为配置引擎增加按 key 选择性导入的语法，不重写配置引擎。
- 不拆进局准备组件（GameUI/EndlessRunner），不改变任务流程逻辑。
- 不修改大漠绑定、输入注入、截图或窗口认领协议；多开 PID/PPID 判定与命名互斥锁语义保持不变。
- 不在本次实施长期候选议题（如 `bind_mode` 是否应归为任务参数、英雄文件里的进局参数、配置 UI 更大范围整改）。

## Decisions

### 1. KK 拆分为目录内两个实体文件

采用与 `war3/war3.toml` 相同的“目录内同名文件”布局：

- `kk/kk.toml`：完整 KK 平台操作配置，配置名仍为 `kk`，配置点路径保持 `kk.main`、`kk.room`、`kk.bind_mode` 等不变。
- `kk/hotkeys.toml`：物品栏快捷键实体，配置名 `kk.hotkeys`，配置点路径为 `kk.hotkeys.inventory_slots`。

选择该布局而不是保留根 `kk.toml` 再加 `kk/hotkeys.toml`，是因为目录布局能明确表达 `kk` 命名空间下存在多个实体，且 loader 已声明支持该回退布局。实现时先补一个针对 `load_task("kk")` 的回归测试，验证同名目录布局实际生效，再移动文件。

`kk/hotkeys.toml` 是纯共享数据文件：`extends = []`，不继承 `base` 或完整 `kk`，避免把平台/环境配置重新带入闭包。

### 2. 快捷键走“引擎引用实体 + 派生”，不进任务 extends

不让任务声明 `extends = ["kk.hotkeys"]`。否则仍是用继承表达共享数据引用，会把实体验证、打包和用户补丁语义重新绑回继承闭包。

在 `_load_merged` 中增加一个狭窄的引用实体合并步骤：

1. 正常构建任务 extends 闭包；
2. 若结果含 `hero` 配置，加载并合并 `kk.hotkeys` 这一个共享实体到 `kk.hotkeys.*`；
3. 应用用户补丁，使 `kk.hotkeys.inventory_slots` 补丁参与校验与覆盖；
4. 在现有派生阶段从补丁后的 `kk.hotkeys.inventory_slots` 注入 `hero.inventory_slots`；
5. 若 `hero.inventory_slots` 已由英雄/任务/补丁显式提供，不覆盖。

该实体合并不是 `extends`：不进入 `_extends` 映射、不参与 `get_task_view`，provenance 仍记录来源为 `kk.hotkeys`。触发条件限定为结果含 `hero`，避免 `load_task("base")`、纯 KK 平台配置等非英雄场景被注入无关数据。

替代方案：在每个英雄或任务中显式写快捷键引用键。该方案需要新增配置语法/约定且没有当前需求的额外收益，否决。

### 3. “完整 KK 平台配置”用平台能力键判定，而不是 `kk` 根存在

合并 `kk.hotkeys` 后，局内任务结果里会出现 `kk.hotkeys`，因此不能再以 `cfg.get("kk")` 是否存在判断任务是否需要 KK 平台。实现中提供单一判定辅助（例如检查 `kk.window_title`/`kk.main` 等平台操作必备键是否存在），供以下消费方共用：

- 配置 UI 是否暴露/保存 `kk.bind_mode`；
- EXE 入口是否需要为完整 `kk` 闭包做兼容处理；
- 集成测试判断闭包是否含完整 KK 平台配置。

`kk.hotkeys` 单独存在时不视为完整 KK 平台配置。

### 4. 任务 extends 按实际 KK 消费收敛

直接规则：任务代码构造/使用 KK 平台业务对象，才在任务 TOML 中继承 `kk`。

- 保留 `kk`：`endless/endless.toml`、`others/game_count.toml`。
- 移除直接 `kk`：其余任务文件；编排任务依赖的原子/子任务移除后，闭包中的传递 `kk` 也自然消失。
- 保留 `endless` 与 `game_count` 中有效的 `[kk] bind_mode`；删除 `fishing`、`timed_quit`、`ingame_special`、`daily_reputation` 中无人消费的 `[kk] bind_mode`。
- `[war3] bind_mode` 属于 war3 输入注入配置，仍按现有语义保留，不因本变更清理。

`endless_single.py` 当前不直接使用 KK 平台业务，因此 `endless_single.toml` 不继承 `kk`；多局 `endless` 需要跨局 KK 操作，自己显式继承 `kk`。

### 5. 配置 UI 以后端闭包为权威，前端只按可用字段序列化

后端 `_global_fields` 不再无条件返回 `kk_bind_mode`：只有基线闭包含完整 KK 平台配置时才返回该字段。保存接口同样以基线闭包过滤 `_GLOBAL_PATHS`，即使旧前端或手工请求携带 `kk_bind_mode`，也不得为无 KK 闭包任务写入补丁。

前端 `serializeDraft` 不再无条件把同一个运行模式同时写入 `war3_bind_mode` 与 `kk_bind_mode`：

- `war3_bind_mode` 可用时始终写；
- `kk_bind_mode` 只有后端返回/基线可用时才写；
- 多局任务保持“运行模式同时作用于 war3 与 KK”的现有交互，局内任务只写 war3。

### 6. EXE 与打包按新边界修正

`apply_exe_env_overrides` 不再对每个 exe 无条件 `load_task("kk")`。它只需要保证当前任务闭包及确实会被独立加载的 `base`/`war3.jiubing2` 缓存获得 exe 路径覆盖；完整 `kk` 缓存仅在当前任务闭包判定为 KK 平台任务时处理，避免为局内 exe 创建不必要的 KK 闭包缓存。

`exe/build_all.py` 的最小化复制基于 extends 闭包，而 `kk.hotkeys` 是引擎引用实体，不在 extends 闭包内。打包种子显式加入 `kk.hotkeys`（与 `base`、`war3.jiubing2` 这类运行时必加载种子同级），保证所有任务 exe 都能读取默认快捷键实体；完整 `kk` 仍只随 `endless`/`game_count` 的闭包进入包。

### 7. lint 守卫识别“绝对寻址段属主”

在现有 lint 的绝对寻址段检查上强化属主判定：

- 对一个绝对寻址段（如 `[kk]`、`[base.float_window]`、`[war3.jiubing2.tasks.others.fishing]`），找能提供该段的最深配置文件作为属主；
- 属主配置必须出现在该任务的 extends 闭包中；
- 不在闭包中报错误，而不是仅警告“疑似笔误”。

这把“因为闭包误带完整 kk，所以 `[kk] bind_mode` 看似合法”的误导消除：`[kk]` 的属主是 `kk`，任务若不继承 `kk` 即报错。`kk.hotkeys` 是引擎引用实体，不是绝对寻址补丁的属主逃生通道。

### 8. 用静态一致性测试覆盖 17 个任务

新增/调整集成测试：

- 枚举 `tasks/**/*.toml`，加载闭包并用平台能力键判断是否含完整 KK；
- 对存在一一对应任务模块的配置，静态扫描模块是否导入/使用 KK 平台业务模块；
- 两者不一致即失败，错误消息列出任务配置名、模块路径与不一致方向；
- 保留“每个含英雄物品栏的任务都有 `hero.inventory_slots`”测试，但断言来源不再要求完整 `kk`；
- 增加闭包矩阵断言：`endless`、`game_count` 含完整 KK，其余局内任务不含完整 KK。

### 9. 补丁路径迁移接入启动链路

`path_migrations.json` 增加下一发布版本（当前 changelog 已有未发布 v0.1.3，迁移条目按 v0.1.3 规划）：

```json
{
  "version": "0.1.3",
  "paths": {
    "kk.inventory_slots": "kk.hotkeys.inventory_slots"
  }
}
```

同时在用户库打开/初始化链路调用既有 `apply_path_migrations`，应用版本取自包元数据或项目版本单一来源。迁移沿用现有保护：冲突标 orphaned、不覆盖、不删除；迁移失败依赖用户库备份恢复机制。

`kk.bind_mode` 不做路径迁移：它没有被重命名，只是在部分任务闭包中失去目标；这些补丁应由现有补丁校验自然标记为失效/orphaned 并展示给用户。

### 10. 文档规则落在两个入口

在 `docs/modules/config.md` 写入判定规则：

- 继承：B 是 A 的变体/编排/分层覆盖，沿用 A 的大部分值并需要 A 的整体语义；
- 引用：B 只使用 A 的一部分且只读，A 描述世界对象（地图、平台、场景、物品、英雄、路线、快捷键），优先实体 + 引用或显式派生。

在 `docs/guides/new-task.md` 更新新增任务模板与检查清单：默认模板不再写 `kk`/`[kk] bind_mode`；只有任务代码实际进行 KK 大厅/房间操作时才继承 `kk`；物品栏快捷键不需要也不允许通过继承完整 `kk` 获取。

## Risks / Trade-offs

- [移动 `kk.toml` 到 `kk/kk.toml` 破坏文件枚举或打包路径] → 先补 loader 回归测试；同步修正打包/测试中的硬编码路径，lint 枚举按同名目录布局归一化。
- [`kk.hotkeys` 使 `kk` 根在局内任务结果中存在，消费方误判为完整 KK] → 提供唯一“完整 KK 平台配置”判定辅助，UI/EXE/测试共用。
- [引擎隐式合并 `kk.hotkeys` 可能形成新的隐性耦合] → 仅限一个实体、仅在 `hero` 存在时触发；provenance 明确记录 `kk.hotkeys`，文档说明这是引用实体派生而非 extends。
- [编排任务的传递闭包遗漏某个子任务依赖] → 逐任务跑 `config order`/集成闭包测试，必要时保留场景、英雄或任务间继承；本变更只移除 `kk`，不重构其他依赖。
- [用户库迁移版本与应用版本不一致导致补丁不迁移] → 迁移条目按 v0.1.3，实施时以项目版本单一来源接线，并用临时 SQLite 库做升级测试。
- [`endless`/`game_count` 行为回归风险] → 保留完整 `kk` 与 `[kk] bind_mode`；自动化测试通过后，多局流程实机回归必须由用户安排并明确授权。

## Migration Plan

1. 先补测试与 lint 见证现状中的关键约束（loader 同名目录、快捷键注入、完整 KK 判定）。
2. 拆配置文件并改核心派生管线；此阶段保持 `endless`/`game_count` 闭包完整。
3. 分批修正任务 extends 与死配置，先原子/独立局内任务，再编排任务，最后多局任务回归检查。
4. 修正 EXE 入口、打包种子、配置 UI 前后端。
5. 接入补丁路径迁移并补 SQLite 升级测试。
6. 更新 lint、集成测试与文档；运行 `python -m GameBot.config lint`、相关 unit/integration 测试、前端测试/构建。
7. 自动验证完成后，由用户决定是否安排 `endless` 与 `game_count` 实机回归。

回滚：按提交逆序恢复任务 TOML、`kk` 文件布局与 `core.py` 派生逻辑；用户库补丁迁移本身只改路径且有备份/ orphaned 保护，不回滚用户库。若需紧急运行旧版本，使用旧分支/旧包，不让新旧版本并发写同一用户库。

## Open Questions

- 无。快捷键命名已确认为 `kk.hotkeys`；迁移版本按当前未发布 v0.1.3 规划，若实施前版本号策略变化，只需同步调整迁移条目版本，不改变本设计。
