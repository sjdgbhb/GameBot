# Tasks

> 分两阶段（见 design.md「依赖链长」风险缓解）：阶段一纯 TOML 可先行，阶段二依赖 `config-ui-redesign` 的 SQLite 用户层落地。

## 1. 系统路线 TOML 层（阶段一）

- [x] 1.1 设计并落地系统路线 TOML 格式：新增 `config/data/war3/jiubing2/routes/` 目录，路线含稳定 id/显示名/type=execution/点位数组（结构与原内联 points 一致）；loader 按任务 `route` 引用加载路线文件并在构建期注入点位；验证：`uv run python -m GameBot.config lint` 无错误，`config dump` 任务视图可见 `route` 引用与注入后的 `points`
- [x] 1.2 迁移 `endless_single.toml` 内联 `[[this.points]]` → 系统路线 `endless_main`，任务 TOML 改写为 `route = "endless_main"`；验证：任务 TOML 源文件无 points，`config dump war3.jiubing2.tasks.endless.endless_single` 含 route 引用与注入后的 points
- [x] 1.3 迁移 `patrol_loot.toml`：各 `route_presets` 抽为独立系统执行路线（id 按场景语义命名），删除 `route_presets`/`route_scheme` 键改 `route` 引用；验证：任务 TOML 源文件无 route_presets/route_scheme/points，dump 含 route 引用与注入后的 points
- [x] 1.4 迁移 atomic 系列（venomous_snake/snake_egg/swift_beast/little_flame_snake/blackstone_gate_harassment）与 `achievements/personal` 的内联 points；验证：全部任务 TOML 源文件无内联 points，dump 含注入后的 points，`lint` 通过
- [x] 1.5 执行路线 `scene` 字段定论（design.md Open Question）：确认运行层消费方式后决定写入 schema 或丢弃原型维度；验证：结论记录到 design.md 并同步迁移数据

## 2. 引用解析与运行层适配（阶段一）

- [x] 2.1 配置构建期新增路线解析步骤：补丁应用完成后按 `route` 键解析（系统层→用户层查找），命中注入任务视图 `points`，未命中报错指明任务名与缺失 id；补单测覆盖命中/缺失两类场景；验证：`uv run pytest` 相关用例通过
- [x] 2.2 `patrol_loot.py` 废弃 `_resolve_points` 三层机制（user points 优先/preset 回退），改为直接消费注入的 points；验证：单测/行为等价检查通过
- [x] 2.3 行为等价验证：迁移前后 `config dump` 各任务最终生效 points 逐字段对比一致（写一次性对比脚本验证后删除）；`endless` 等复合任务继承链引用解析正确
- [x] 2.4 迁移兼容性检查：确认 redesign 后当前无 `<任务>_<玩家>.toml` 变体拆分文件；系统任务 TOML 均无内联 points/route_presets 残留，patrol 预设已转为独立路线引用；验证：lint + dump 通过

## 3. 用户路线存储（阶段二，依赖 config-ui-redesign）

- [x] 3.1 SQLite 用户库新增 `routes` 表（id/显示名/类型/内容 JSON blob），含数据库版本迁移；验证：核心库单测——建表升级、CRUD round-trip
- [x] 3.2 路线命名唯一性约束实现：用户路线不得与系统路线/其他用户路线撞名；升级后系统新增路线与既有用户路线撞名时加载报错提示；验证：单测覆盖两类撞名场景
- [x] 3.3 引用解析接入用户层：构建期查找顺序系统层→用户层接通 SQLite；验证：单测——用户路线被引用时正确注入
- [x] 3.4 用户路线纳入配置库导出/导入备份：导出 routes 表完整内容；导入按 id/显示名判冲突并走逐条抉择，旧 v1 备份无 routes 字段兼容；验证：备份 round-trip、冲突 keep/import、v1 兼容单测通过

## 4. 引用完整性与导航路线合并（阶段二）

- [x] 4.1 引用反查 API：扫描系统任务配置 + 全部方案/账号补丁，返回路线引用方清单与计数；验证：API 单测覆盖多引用/零引用场景
- [x] 4.2 删除保护在 API 层强制：被引用路线删除返回错误并列引用方；验证：API 单测通过
- [x] 4.3 EntityRegistry 构建时合并用户层导航路线，`route(ref)`/`routes_from` 对用户层透明；验证：`tests/unit/test_entity_registry.py` 扩展用例通过
- [x] 4.4 fork API：复制模板内容建用户路线 + 调用方引用自动切换；验证：API 单测——fork 后引用已切换且模板内容完整复制

## 5. 配置 UI（阶段二）

- [x] 5.1 路线管理页：一级菜单"路线"入口，列表按类型分组、系统区只读/用户区可编辑、显示名/引用计数可见；验证：前端页面可浏览全部路线，系统路线编辑操作不可用
- [x] 5.2 任务页编辑器接入引用模型：顶部路线选择器显示当前引用，编辑写入路线实体而非任务配置；验证：界面编辑后 `config dump` 任务配置无 points 残留、路线实体已更新
- [x] 5.3 新建流转：任务页内"以模板创建"/"空白创建"两种入口，创建后引用自动切换；验证：界面操作走完 fork 流转，引用切换正确
- [x] 5.4 影响范围提示：编辑被多处引用的路线时展示"修改后将影响以下任务"清单（纯提示无确认）；验证：spec「共享编辑的影响范围提示」两场景界面行为符合
- [x] 5.5 导航路线编辑形态：按类型呈现锚点/传送条目编辑控件；验证：编辑导航路线不显示动作流控件

## 6. 迁移与收尾（阶段二）

- [x] 6.1 `user_configs.json` 存量 points 覆盖迁移：redesign 迁移工具扩展——points 覆盖转为用户路线实体 + 引用补丁；验证：迁移后 dump 生效值与迁移前一致
- [x] 6.2 文档更新：`docs/modules/config.md`（路线实体/引用/双层存储）、`docs/guides/config-ui-design.md`（路线管理页与编辑器引用模型）、AGENTS.md 专题入口如需；验证：人工复核文档与实现一致
- [x] 6.3 路线实体归属去重：蛇蛋改引用共享 `venomous_snake` 路线并删除 `snake_egg` 路线实体；`personal` 不再作为独立路线实体，MultiAtomic 运行层按 atomic_tasks 动态组合原子路线；验证：`tests/integration/test_personal_route_composition.py` 与路线引用/配置 UI 测试通过
