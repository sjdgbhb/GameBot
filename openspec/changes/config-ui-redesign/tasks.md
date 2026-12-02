# Tasks

## 1. SQLite 存储层（config-store）

- [x] 1.1 新建 `src/GameBot/config/store/` 模块：数据库定位（`%LOCALAPPDATA%\GameBot\user_config.db`）、连接管理（WAL 模式）、schema 初始化（accounts/profiles/overrides 三表 + PRAGMA user_version），验证：单元测试在干净临时目录下自动建库建表成功
- [x] 1.2 实现 schema 版本迁移框架（按 user_version 差量顺序执行迁移脚本，失败保护原库），验证：单测模拟 v1→v2 迁移，数据保留且版本号更新
- [x] 1.3 实现 accounts/profiles CRUD + overrides 按 scope/path 读写（UPSERT 语义），验证：单测覆盖增删改查、UNIQUE(scope,path) 约束、profile 级联查询
- [x] 1.4 实现导出/导入备份（全量 JSON dump，导入冲突检测与逐条抉择回调），验证：单测导出→清库→导入后数据一致，冲突时回调被正确触发

## 2. 配置解析引擎扩展（config-resolution）

- [x] 2.1 实现补丁应用器：TOML 链 `_build` 完成后按 global→task→account→profile 顺序应用补丁（dot-path 寻址、叶子覆盖/子树整树替换语义），验证：单测覆盖四级优先级覆盖、子树整树替换不逐元素合并
- [x] 2.2 实现补丁校验器（path 存在性 + 类型与默认值兼容），失效补丁跳过并标记 orphaned 写回 DB，验证：单测类型不匹配/路径不存在两种失效场景，加载不中断
- [x] 2.3 扩展 provenance 追踪：补丁覆盖逐层记录（来源 scope 与各层原始值可查），验证：单测查询某字段来源链，TOML 层与各级补丁层完整
- [x] 2.4 改造 `Config.load_task`：接受可选 profile 上下文，合并补丁后固化快照；移除 `_apply_user_overrides`/`user_configs.json` 旧链路（不做并行兼容），验证：现有测试套件适配后全绿 + 新增 profile 加载单测
- [x] 2.5 实现 path 迁移表应用器（启动时按 app_version 差量应用 path_migrations.json，含 null 删除标记），验证：单测旧路径补丁被改写、无迁移条目时标记 orphaned

## 3. 方案管理与启动集成（config-profiles）

- [x] 3.1 实现 profiles 业务层：方案创建/复制/编辑封装（hero 补丁特殊处理——复用现有英雄替换逻辑），验证：单测复制方案后两方案独立、hero 切换后英雄链正确替换
- [x] 3.2 任务入口支持 `--profile` 参数：runner 入口解析方案→加载合并配置→以方案账号为 target_player，验证：`--help` 可用 + 单元级集成测试确认 target_player 正确传入 claim 流程
- [x] 3.3 抽取 `_remap_user_cfg` 键映射逻辑到 `config/system/` 公共模块（各 exe 入口去重复），验证：grep 确认各 `exe/*/\*_exe.py` 引用公共模块，行为不变
- [x] 3.4 实现迁移工具：user_configs.json（按 `_USER_KEY_ROUTES` 反解）+ 变体 TOML 扫描 → 生成 accounts/profiles/overrides，原文件不动，验证：用真实 config/data 变体跑迁移，抽样人工核对转换结果一致
- [x] 3.5 迁移结果核对报告：迁移工具输出逐条转换对照（原文件键路径 → DB scope/path/value），供人工抽样核对，验证：用真实配置跑迁移，核对报告无意外差异

## 4. Web 后端重写

- [x] 4.1 schema 自动生成服务：tomlkit 只读解析配置树提取类型/默认值/注释说明，输出字段元数据 API，验证：新增一个测试用 TOML 字段后 API 自动包含该字段，无代码变更
- [x] 4.2 合并视图 API：按方案（或无方案）返回合并后配置树 + provenance 来源标注 + 每层原始值，验证：API 测试覆盖继承层与补丁层的来源链完整性
- [x] 4.3 补丁编辑 API：叶子值写入/删除（还原）、作用域选择、危险字段标记清单（走 TOML 配置而非硬编码），验证：API 测试写入→合并视图可见→删除后还原继承值
- [x] 4.4 方案管理 API：profiles/accounts CRUD、方案复制、失效补丁列表与处理、导出导入端点，验证：API 测试全覆盖
- [x] 4.5 启动集成 API：按方案启动任务（复用现有子进程+日志机制）、运行状态查询、新增停止接口，验证：启动测试任务（非实机）状态可查可停

## 5. Vue 前端扩展

> 方向已按 2026-11-29 UI 原型定稿修订（见 design.md「UI 原型定稿」节）：
> **卡片式分节编辑**（基础/英雄/高级/路线四卡 + 左右两列布局），原"配置树合并视图/通用叶子编辑器"方向已被用户否决，不再实施。
> 原型（mock 数据）已完成多局无尽类型：`config_ui/frontend/src/pages/PlanPage.vue`；以下任务为接真实后端与扩展其余任务类型。

- [x] 5.1 前端接真实后端：mock store 替换为 FastAPI 数据（方案列表/账号/配置快照/补丁保存），快照式 dirty 语义保留，验证：界面编辑→保存→重载后数据一致
- [x] 5.2 多任务类型配置页：巡逻拾荒/钓鱼挂机/圣痕强化按定稿布局扩展（类型差异字段走元数据驱动），验证：各类型切换渲染正确、保存补丁 scope/path 正确
- [x] 5.3 结构化专用编辑器后端化：路线节点编辑器（增删/拖拽/插入/动作序列）、物品栏编辑器、英雄技能池（英雄池从 TOML 提取），验证：路线编辑保存后重载一致
- [x] 5.4 方案列表首页：方案 CRUD、复制、启动/停止按钮、运行状态，验证：界面创建方案→启动→停止全流程（非实机任务）
- [x] 5.5 失效补丁处理界面：置顶提示、逐条详情、删除/重新指定操作，验证：手工构造失效补丁后界面正确呈现与处理
- [x] 5.6 危险字段警示交互：编辑危险字段时确认弹窗与高级区域收纳，验证：手动验证 bind_mode 编辑有确认拦截

## 6. Electron 集成与分发

- [ ] 6.1 Electron 工程搭建（electron + electron-builder，复用 frontend/dist），主进程 spawn Python 后端（loopback 随机端口 + token），验证：dev 模式双击启动窗口加载前端成功
- [ ] 6.2 Python 后端 PyInstaller 打包为随 Electron 分发的子进程，验证：打包后干净目录双击运行，配置器完整可用（建库/方案/编辑全流程）
- [ ] 6.3 exe 配置选择窗口改造：`config_select.py` 读 DB 方案列表替代现有 TOML 变体扫描，验证：exe 启动流程选择方案正常（需游戏窗口实机验证，须用户确认环境）
- [ ] 6.4 分发流程集成：build_all.py 扩展或独立打包脚本，build_info.json 溯源沿用，验证：构建产物在干净目录首次运行自动建库

## 7. 收尾与文档

- [ ] 7.1 旧机制移除：删除 user_configs.json 加载、`_USER_KEY_ROUTES`、变体 TOML 作为继承链节点的加载路径及不再被引用的代码，验证：grep 无残留引用，测试套件全绿
- [ ] 7.2 文档更新：docs/modules/config.md、web.md 重写，AGENTS.md 多开单任务一节更新为新方案机制，验证：文档与实际行为一致
- [ ] 7.3 CHANGELOG 当前版本小节更新 + uv lock 同步，验证：构建通过
- [ ] 7.4 端到端实机验证：迁移真实账号配置→双开方案跑 endless→升级模拟（替换程序文件）确认数据无损，验证：需游戏窗口 + 需 KK 房间（须用户确认实机环境）
