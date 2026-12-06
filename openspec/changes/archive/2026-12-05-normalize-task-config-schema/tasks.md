# Tasks

## 1. Schema 校验基础

- [x] 1.1 新增轻量任务 schema 校验模块（建议 `src/GameBot/config/system/task_schema.py`），实现 canonical 字段类型检查、旧字段/保留字扫描、`name`/`description` 必填检查、`[kk]` 边界检查；用单元测试覆盖 spec 中各拒绝场景，`uv run pytest tests/unit -k task_schema` 通过
- [x] 1.2 将 schema 校验接入配置加载链路（合并任务树后、runner 使用前），确保旧字段在加载期失败且错误包含完整配置路径；用临时旧字段 fixture 的集成测试验证报错，`uv run pytest tests/unit tests/integration -k config` 通过
- [x] 1.3 让 `config lint` 复用同一 schema 规则并输出文件级诊断；用含旧字段与缺 `description` 的临时任务文件验证 lint 失败，移除恶例后 lint 通过

## 2. 出厂 TOML 硬切换

- [x] 2.1 迁移所有任务元数据：基础任务补齐非空 `description`，删除空 `hero_skills` 与所有 `combat_mode`；运行 TOML 扫描确认无残留 `combat_mode`/`hero_skills`，且 schema/lint 不再报元数据错误
- [x] 2.2 迁移循环控制字段：`task_times`/`max_times`/`games`/`patrol.rounds` → `loop.count`，`loop_interval_time`/`fishing_interval_time` → `loop.interval`；运行文本扫描确认旧字段在 `src/GameBot/config/data/war3/jiubing2/tasks/` 无残留
- [x] 2.3 迁移接近参数：所有 `npc_walk_mode`/`npc_walk_time` → `[this.approach] walk_mode/walk_time`；运行文本扫描确认 `npc_walk_` 在任务 TOML 无残留，配置加载测试通过
- [x] 2.4 迁移 personal 多原子编排：`atomic_tasks`/`route_segments` → `this.orchestration.*`；用配置加载断言 personal 视图包含 orchestration 且不包含顶层编排字段
- [x] 2.5 迁移 daily_reputation 固定子任务编排：`blackstone`/`forest` 与 `enable_*` → `orchestration.blackstone/forest`，循环间隔进入子作用域 `loop.interval`；用配置加载断言启停与间隔路径正确
- [x] 2.6 迁移 ingame_special 可选子流程：`enable_reputation`/`enable_fishing` → `orchestration.reputation/fishing.enabled`；用配置加载断言启停路径正确
- [x] 2.7 审核所有任务 TOML 的 `route`、`[hero]`、`[war3]`、`[kk]` 顶层覆盖，删除机械补齐或无消费方的段；运行 schema/lint 与配置加载测试确认无违规

## 3. Runner 读取点硬切换

- [x] 3.1 更新 personal/base 与个人成就 runner：只读取 `loop.count`/`loop.interval` 与 `orchestration.atomic_tasks`/`route_segments`；用 mock 配置单元测试证明旧字段存在时不被消费且 schema 校验失败
- [x] 3.2 更新 atomic/base 与五个原子任务调用链：只读取 `approach.walk_mode`/`approach.walk_time`；用单元测试验证接取/补提交接近参数来自新路径
- [x] 3.3 更新 fishing、paladin_wind_dragon、patrol_loot runner 的循环读取为 `loop.count`/`loop.interval`；分别用 mock 配置测试验证次数/轮数行为不变
- [x] 3.4 更新 endless、endless_single、game_count、upgrade_stigmata 的循环/间隔读取；用相关单元测试或 mock 配置验证局数与间隔行为不变
- [x] 3.5 更新 daily_reputation 与 ingame_special 编排读取为 `orchestration.*`；用 mock 配置测试验证子任务启停、黑石/森林参数与间隔行为不变
- [x] 3.6 全局搜索 runner 与业务代码中的旧字段名并删除双读/死读取；`rg "task_times|max_times|games|loop_interval_time|fishing_interval_time|npc_walk_|combat_mode|hero_skills" src/GameBot` 仅剩迁移表、测试恶例或文档说明中的必要引用

## 4. 用户补丁路径迁移

- [x] 4.1 扩展 `path_migrations.py`：支持单路径段内 `*` 通配、通配回填、最长旧路径优先，并保持 null/冲突标记 orphaned 语义；用单元测试覆盖基路径、变体路径、子路径后缀、冲突与删除五类情况
- [x] 4.2 在 `config/data/path_migrations.json` 添加 `0.2.0` 迁移条目，覆盖 design.md 决策 8 的全部映射；用临时 sqlite 用户库测试验证 `games`→`loop.count`、变体 `npc_walk_*`→`approach.*`、`combat_mode`→orphaned
- [x] 4.3 确认应用版本发布机制会触发 `0.2.0` 差量迁移；用注入 `app_version` 的现有 store 测试验证 `(旧版本,0.2.0]` 条目只应用一次

## 5. 配置 UI、schema 生成与模板

- [x] 5.1 更新配置 UI 各任务表单绑定：循环写 `loop.count/interval`，接近写 `approach.*`，启停写 `orchestration.*.enabled`；删除 `combat_mode` 控件；用前端单元测试或组件检查确认保存补丁路径为新 schema
- [x] 5.2 更新 schema 生成/任务字段元数据，使 UI 只暴露新字段；运行配置 UI 相关测试并检查生成 schema 不含旧字段
- [x] 5.3 更新 `python -m GameBot.config new <任务名>` 模板，包含必填 `name`/`description` 和规范示例，不生成旧字段；执行命令生成临时任务并 diff 验证模板内容
- [x] 5.4 更新配置 UI 文案中的次数单位说明（提交次数/抛竿次数/局数/轮数），避免 `count` 统一命名造成误解；用页面快照或组件测试确认标签正确

## 6. 文档与集成验收

- [x] 6.1 更新配置系统、任务开发、多开变体与相关模块文档中的字段示例；`rg "task_times|max_times|loop_interval_time|fishing_interval_time|npc_walk_|combat_mode|hero_skills" docs` 无过期示例（历史迁移说明除外）
- [x] 6.2 运行全量非实机测试与 lint：`uv run pytest tests/unit tests/integration`、`uv run ruff check .`、`python -m GameBot.config lint` 全部通过；若并行未归档变更导致无关失败，记录并区分本变更失败
- [x] 6.3 做一次配置加载快照验收：加载全部出厂任务，断言每个基础任务有 `name`/`description`，无旧字段，单一路线/多原子编排的 route 边界符合 spec；输出或测试断言作为验收证据
- [x] 6.4 不执行实机测试；在 PR/变更说明中明确“未做需游戏窗口或需 KK 房间验证”，并列出建议用户实机抽查的任务清单
