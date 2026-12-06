# Proposal: 配置体系重构——图形化配置器与用户层数据库

## Why

用户目前必须手动编辑 TOML 文件来配置任务，体验差且容易出错：继承链层层引用导致用户看不到最终生效值；多开变体需要手写 `<任务>_<玩家名>.toml`；现有 Web 配置端只有 6 个硬编码 schema 的任务可用，默认值看不到继承合并结果。需要一个覆盖全部配置的图形化方案管理体系。

## What Changes

- 引入**分层混合配置架构**：TOML 继承链作为只读出厂层（保留现有 extends/深合并/provenance 机制），SQLite 单文件作为用户层唯一写入口
- 新增 **SQLite 用户配置库**（`%LOCALAPPDATA%\GameBot\user_config.db`），含三张核心表：`accounts`（KK 账号）、`profiles`（具名任务方案）、`overrides`（通用 path→value 补丁，分 global/task/account/profile 四级作用域）
- 新增**具名任务方案（profile）**概念：用户保存"刷装备任务1/2"这类方案（绑定基础任务 + 账号 + 全部差异配置），运行时选方案直接启动，替代现有变体 TOML 机制（**BREAKING**：`<任务>_<玩家名>.toml` 变体文件机制废弃，需迁移工具）
- 新增**通用覆盖机制**：任意配置树叶子值均可被用户层补丁覆盖（按 dot-path），替代现有 `_USER_KEY_ROUTES` 白名单 + `user_configs.json`（**BREAKING**：`user_configs.json` 格式废弃，需一次性迁移）
- 新增 **Electron + Vue3 桌面配置器**：复用并扩展现有 Web 前端；schema 从 YAML 配置树自动生成；展示继承合并后的真实生效值并标注每层来源（provenance）；exe 用户双击即用
- 任务启动方式变更：支持 `--profile` 参数按方案启动；多开启动不再需要预建变体文件
- 升级保障机制：DB 与安装目录物理隔离（升级整体替换程序文件不触碰 DB）、路径迁移表、失效补丁校验与 UI 展示（永不静默删除用户数据）、配置导出/导入备份

**环境影响**：仅主环境 .venv（Electron/Vue 前端、FastAPI 服务、SQLite、配置合并引擎均运行在主环境）。不触碰大漠桥接 .venv-dm，不涉及输入注入或截图，与"双环境隔离""禁止 dx 截图"约束无冲突。

**回滚思路**：不做新旧机制并行兼容——旧机制（`user_configs.json`/`_USER_KEY_ROUTES`/变体 TOML 加载）随本变更直接移除，避免双轨代码腐化。仅保留一次性迁移工具将既有用户配置转换入库。回滚靠 git 分支整体回退，用户 DB 数据独立存放不受影响。

## Capabilities

### New Capabilities

- `config-store`: SQLite 用户层存储——schema 定义（accounts/profiles/overrides）、数据库版本迁移、路径迁移表应用、失效补丁检测与保留、导出/导入备份、与安装目录的物理隔离
- `config-resolution`: 配置解析引擎——TOML 继承链合并后应用四级作用域补丁（global→task→account→profile）、provenance 逐层来源追踪、补丁类型校验、结构化子树覆盖语义、运行任务的只读快照
- `config-profiles`: 方案与账号管理——profiles/accounts CRUD、方案复制、英雄切换、profile 维度补丁编辑、按方案启动任务（`--profile`）、多开账号隔离与 claim_registry 集成、变体 TOML/user_configs.json 迁移工具
- `config-ui`: 图形配置器——Electron 桌面壳 + Vue3 前端、配置树合并视图（provenance 来源标注）、任意叶子值编辑、结构化字段专用编辑器（路线点位/物品栏/英雄）、失效补丁处理界面、方案列表启动入口

### Modified Capabilities

（无——现有 specs 仅 claim-registry/window-claim，本次不变更其需求；多开认领机制原样复用）

## Impact

- **配置系统**：`src/GameBot/config/system/`（loader/resolver/builder/user 的覆盖逻辑重构）、新增 `config/store/`（SQLite 层）与 `config/profiles/`（方案管理）
- **Web 端**：`src/GameBot/web/` 后端重写（消灭 `TASK_SCHEMAS` 硬编码与字段白名单，改为 schema 自动生成 + 合并视图 API），前端大规模扩展
- **Electron 壳**：新增桌面打包（electron + electron-builder），exe 分发形态变化
- **任务入口**：runner 各任务入口支持 `--profile`；exe 入口 `_remap_user_cfg`/`config_select` 机制重构
- **废弃**：`user_configs.json`、变体 TOML 文件机制（提供一次性迁移工具）
- **文档**：docs/modules/config.md、web.md 重写，AGENTS.md 多开单任务一节更新
- **新增依赖**：主环境无新增 Python 依赖（SQLite 用标准库 sqlite3）；Node 侧新增 electron/electron-builder 工具链
