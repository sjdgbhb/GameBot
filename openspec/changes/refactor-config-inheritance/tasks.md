# Tasks

## 1. 实施基线与保护

- [x] 1.1 复核当前脏工作区中 `add-route-management` 相关改动（重点 `src/GameBot/config/system/core.py`、`config_ui/server.py`、前端 `store/mock.ts`、用户库文件），确认实施时只在其现状上增量修改、不回滚；验证：`git status --short` 与 `git diff -- <文件>` 已检查并记录冲突点。
- [x] 1.2 运行基线聚焦测试并记录既有失败/通过状态，避免把旧问题误判为本变更回归；验证：执行 `uv run pytest tests/unit/test_config.py tests/unit/test_config_edge.py tests/unit/test_exe_entry.py tests/integration/test_config_structure.py` 并保存结果摘要。

## 2. KK 配置拆分

- [x] 2.1 为 loader 的“目录内同名文件”布局补回归覆盖，并修正 lint 的配置枚举对 `kk/kk.toml`、`war3/war3.toml` 这类布局的 canonical 名称处理；验证：新增/调整的单元测试覆盖 `load_task("kk")` 与 lint 枚举，且 `uv run pytest tests/unit/test_config.py` 通过。
- [x] 2.2 将 `src/GameBot/config/data/kk.toml` 迁移为 `src/GameBot/config/data/kk/kk.toml`，把 `inventory_slots` 抽到 `src/GameBot/config/data/kk/hotkeys.toml`（`extends = []`），平台操作字段保持原配置点路径；验证：`uv run python -m GameBot.config dump kk` 含 `kk.window_title/main/room/bind_mode`，`uv run python -m GameBot.config dump kk.hotkeys` 含 `kk.hotkeys.inventory_slots`，且前者不再含 `kk.inventory_slots`。
- [x] 2.3 更新测试、注释与打包脚本中对 `kk.toml` 文件位置的硬编码引用；验证：搜索 `kk.toml` 不再存在指向旧根文件的过期路径，`uv run pytest tests/integration/test_config_structure.py` 中 KK 配置加载用例通过。

## 3. 配置引擎引用实体与派生

- [x] 3.1 在配置系统增加唯一的“完整 KK 平台配置”判定辅助（以 `kk.window_title`/`kk.main` 等平台能力键为准，`kk.hotkeys` 单独存在不算完整 KK）；验证：新增单元测试覆盖仅 hotkeys、完整 KK、无 KK 三种形状并通过。
- [x] 3.2 在 `_load_merged` 中实现狭窄的 `kk.hotkeys` 引用实体合并：仅结果含 `hero` 时合并到 `kk.hotkeys.*`，不进入 `_extends`/任务视图，并在用户补丁前完成合并；验证：单元测试证明无 `hero` 的 `base` 闭包不注入、含 `hero` 的任务闭包注入且 provenance 来源含 `kk.hotkeys`。
- [x] 3.3 修改 `_inject_inventory_slots` 取值来源为补丁后的 `kk.hotkeys.inventory_slots`，保持 `hero.inventory_slots` 显式值优先；验证：单元测试覆盖默认注入、显式覆盖、用户补丁修改 `kk.hotkeys.inventory_slots` 后派生三种场景并通过。
- [x] 3.4 更新 `combat_helper.py` 与相关注释中的快捷键来源说明，不改变消费方读取 `hero.inventory_slots` 的行为；验证：`uv run pytest tests/unit/test_config.py tests/unit/test_config_item_names.py` 通过，搜索 `kk.inventory_slots` 只剩迁移/兼容说明。

## 4. 任务 extends 与死配置整改

- [x] 4.1 从原子任务与独立局内任务 TOML 中移除直接 `kk` 继承：`atomic/blackstone_gate_harassment.toml`、`little_flame_snake.toml`、`snake_egg.toml`、`swift_beast.toml`、`venomous_snake.toml`、`others/fishing.toml`、`patrol_loot.toml`、`timed_quit.toml`、`endless/endless_single.toml`、`wind_dragon/*.toml`；验证：对这些任务逐个执行 `uv run python -m GameBot.config order <任务名>`，输出不含 `kk/kk.toml`。
- [x] 4.2 从编排/组合任务 TOML 中移除直接 `kk` 继承并复核传递闭包：`achievements/personal.toml`、`reputation/daily_reputation.toml`；`festival/ingame_special.toml` 与 `others/upgrade_stigmata.toml` 不新增 `kk`；验证：这些任务的 `order` 输出不含完整 `kk`，但子任务、场景、英雄依赖仍存在。
- [x] 4.3 保留 `endless/endless.toml` 与 `others/game_count.toml` 的 `kk` 继承及有效 `[kk] bind_mode`；验证：`uv run python -m GameBot.config dump war3.jiubing2.tasks.endless.endless` 与 `...others.game_count` 均含 `kk.window_title` 和 `kk.bind_mode`。
- [x] 4.4 删除 `fishing.toml`、`timed_quit.toml`、`ingame_special.toml`、`daily_reputation.toml` 中无人消费的 `[kk] bind_mode` 段，保留各文件有效的 `[war3] bind_mode`；验证：这四个文件解析后无顶层 `kk` 键，`war3.bind_mode` 值与整改前一致。
- [x] 4.5 批量复核 17 个任务闭包矩阵：只有 `endless.endless` 与 `others.game_count` 含完整 KK，其他任务不含完整 KK 但都按需要有 `hero.inventory_slots`；验证：新增/调整的闭包矩阵集成测试通过。

## 5. EXE 入口与打包

- [x] 5.1 修改 `runner/exe_entry.py`：`apply_exe_env_overrides` 不再无条件 `load_task("kk")`，仅在当前任务闭包判定为完整 KK 平台任务时处理 KK 缓存；验证：`uv run pytest tests/unit/test_exe_entry.py` 通过，并新增/调整用例证明局内任务不会触发 `load_task("kk")`。
- [x] 5.2 修改 `exe/build_all.py`：最小配置种子加入 `kk.hotkeys`，并确保 `kk/kk.toml` 只在 extends 闭包需要时复制；验证：打包单元测试或干运行输出的 keep 集合含 `kk/hotkeys.toml`，局内任务集合不含 `kk/kk.toml`，多局任务集合含 `kk/kk.toml`。
- [x] 5.3 检查 exe 入口说明注释中关于配置文件/绑定模式的过期描述并同步更新；验证：相关注释不再指示局内变体必须写 `[kk] bind_mode`，`uv run pytest tests/unit/test_exe_entry.py` 通过。

## 6. 配置 UI 前后端

- [x] 6.1 修改 `config_ui/server.py`：`_global_fields` 只在闭包含完整 KK 时返回 `kk_bind_mode`，保存接口按基线闭包过滤可写全局路径；验证：`uv run pytest tests/unit/test_config_ui_api.py` 通过，新增用例证明无 KK 闭包任务即使请求携带 `kk_bind_mode` 也不写入补丁。
- [x] 6.2 修改前端 `store/mock.ts`：`serializeDraft` 仅在上下文中存在 `kk_bind_mode` 时写该字段，`war3_bind_mode` 保持独立可用；验证：前端类型检查/构建 `npm run build` 在 `src/GameBot/config_ui/frontend` 下通过。
- [x] 6.3 复核 PlanPage 运行模式交互：多局任务仍一次编辑同时作用于 war3/KK，局内任务只写 war3，不展示失效 KK 字段；验证：相关单元/接口测试通过，必要时用配置器本地页面人工核对（不需游戏窗口）。

## 7. 用户库补丁迁移

- [x] 7.1 在 `src/GameBot/config/data/path_migrations.json` 增加 v0.1.3 条目：`kk.inventory_slots` → `kk.hotkeys.inventory_slots`；验证：JSON 可解析，迁移表单测能读到该条目。
- [x] 7.2 将 `apply_path_migrations` 接入用户库打开/初始化链路，应用版本取项目版本单一来源，且保持任务进程只读语义不被破坏；验证：临时 SQLite 库测试证明升级到 v0.1.3 时补丁路径被改写、meta 版本更新。
- [x] 7.3 补迁移冲突与失效保护测试：目标路径冲突标 orphaned，`kk.bind_mode` 在无 KK 闭包任务中按补丁校验失效且不删除；验证：`uv run pytest tests/unit/test_config_store_patches.py` 通过。

## 8. lint 与一致性守卫

- [x] 8.1 强化 `python -m GameBot.config lint` 的绝对寻址段属主校验：属主配置不在任务 extends 闭包时报错误；验证：构造临时任务写 `[kk]` 但不继承 `kk` 时 lint 报错，合法 `[war3]`/`[base.float_window]`/子任务绝对寻址不误报。
- [x] 8.2 新增任务模块与 KK 使用一致性测试：枚举 17 个任务配置，静态扫描对应任务模块是否导入/使用 KK 平台业务模块，并与闭包是否含完整 KK 比对；验证：测试当前矩阵通过，故意翻转一个用例时失败消息含任务名与不一致方向。
- [x] 8.3 更新 `tests/integration/test_config_structure.py` 中“每个任务闭包都注入 kk 快捷键”的旧假设，改为验证 `hero.inventory_slots` 与完整 KK 判定分离；验证：`uv run pytest tests/integration/test_config_structure.py` 通过。

## 9. 模板与文档

- [x] 9.1 更新 `python -m GameBot.config new` 的普通任务/变体模板：默认不再 `extends "kk"` 或提示写 `[kk] bind_mode`，仅在实际使用 KK 平台业务时说明才继承 `kk`；验证：在临时目录生成新任务模板并检查文本，`uv run python -m GameBot.config lint` 不因模板示例报错。
- [x] 9.2 更新 `docs/modules/config.md`：写入“继承还是引用”的判定规则、`kk.hotkeys` 实体派生说明、完整 KK 判定与补丁路径迁移说明；验证：文档内容与最终代码行为一致，相关示例路径可经 `dump` 验证。
- [x] 9.3 更新 `docs/guides/new-task.md` 与必要的 `docs/guides/config-ui-design.md`：新增任务指南不再建议为快捷键继承完整 KK，配置 UI 文档说明 `kk_bind_mode` 仅在完整 KK 闭包时可编辑；验证：文档中示例 TOML 与新 lint 规则一致。
- [x] 9.4 同步更新英雄/任务 TOML 中“快捷键从 kk.toml 的 inventory_slots 查找”的过期注释；验证：搜索相关注释均改为 `kk.hotkeys` 或 `hero.inventory_slots` 派生说明。

## 10. 总体验证与人工回归

- [x] 10.1 运行完整自动验证并修复失败：`uv run python -m GameBot.config lint`、`uv run pytest tests/unit tests/integration`、前端 `npm run build`；验证：三类命令全部通过或仅剩已确认与本变更无关的基线失败。
- [x] 10.2 对比关键任务迁移前后有效配置，确认除 `kk.inventory_slots` 路径迁移与完整 KK 闭包收窄外无意外配置点变化；验证：`config dump --annotate` 抽查 `endless`、`game_count`、`fishing`、`daily_reputation`、`endless_single`，差异符合 spec。
- [ ] 10.3 **需 KK 房间/需游戏窗口**：在用户明确授权并准备好实机环境后，回归 `endless` 与 `game_count` 的开房/进局/重连相关流程；验证：用户确认实机结果，未授权前不得自动执行。
