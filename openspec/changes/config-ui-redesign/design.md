# Design: 配置体系重构——图形化配置器与用户层数据库

## Context

现有配置体系：`src/GameBot/config/system/`（loader/resolver/builder/user 四个 mixin）实现 TOML extends 继承链合并 + provenance 追踪；用户覆盖走 `user_configs.json` + `_USER_KEY_ROUTES` 白名单（`user.py`）；exe 用户覆盖走中文名 TOML + `_remap_user_cfg`（散落在各 `exe/<task>/<task>_exe.py`）。Web 端（`src/GameBot/web/`，FastAPI + Vue3）只有 6 个硬编码 schema 的任务可配置，`load_task_defaults` 直接读单文件 `[this]` 看不到继承合并结果。多开变体靠手写 `<任务>_<玩家名>.toml` 并作为继承链节点加载。

关键约束：本变更全程在主环境 .venv 内，不触碰 dm_bridge/输入注入/截图链路（无 bind_window/WGC/Layered 影响）；claim_registry 多开认领机制原样复用，仅 target_player 来源从变体 TOML 改为方案账号。

## Goals / Non-Goals

**Goals:**
- 三层架构：配置核心库（UI 无关）→ 服务层（FastAPI 薄壳）→ UI 层（Vue3，Electron 壳/浏览器双形态）
- 补丁机制通用化：任意 dot-path 可覆盖，消灭 `_USER_KEY_ROUTES` 白名单与 `TASK_SCHEMAS` 硬编码
- 方案（profile）为一等公民，替代变体 TOML
- 用户数据与程序文件物理隔离，升级零干预

**Non-Goals:**
- TOML 继承体系（resolver/builder/extends 语义）不重构——它是出厂层，保持现有行为
- 运行时数据统计（跑局记录、收益）入库——未来扩展，本期不做
- 不做远程/多机管理面板
- hero 适配配置（`<任务>_<英雄>.toml`）仍留在 TOML 开发层，不搬进 DB

## Decisions

### 1. 分层混合存储：TOML 出厂层 + SQLite 用户层（而非全量入库）

出厂配置与用户数据本质不同：前者是程序组成部分（随版本整体替换、需 git 版本管理、作者是开发者），后者是逐条积累的用户数据（升级必须保留、作者是玩家）。全量入库会把分层埋进数据库标记位里，升级时需重新发明"区分出厂行与用户行"的迁移机制，还丢失 git diff。文件层整体替换永远安全，因为 DB 里只有用户补丁，升级永远不会碰用户数据。

替代方案（已否决）：全量 SQLite——升级迁移复杂、丢失版本控制、extends 语义需在表结构上重新建模。

### 2. 补丁模型：`(scope, path, value)` 通用覆盖

```sql
CREATE TABLE accounts (
    nickname  TEXT PRIMARY KEY,      -- KK 平台昵称即 target_player
    float_y   INTEGER DEFAULT 100,
    note      TEXT
);
CREATE TABLE profiles (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    task       TEXT NOT NULL,        -- 基础任务路径
    account    TEXT NOT NULL REFERENCES accounts(nickname),
    enabled    INTEGER DEFAULT 1,
    created_at TEXT
);
CREATE TABLE overrides (
    id      INTEGER PRIMARY KEY,
    scope   TEXT NOT NULL,           -- 'global' | 'task:<task>' | 'account:<nick>' | 'profile:<id>'
    path    TEXT NOT NULL,           -- 配置树 dot-path
    value   TEXT NOT NULL,           -- JSON 序列化
    status  TEXT NOT NULL DEFAULT 'active',  -- active | orphaned
    updated_at TEXT,
    UNIQUE(scope, path)
);
```

要点：
- **粒度 = 用户编辑单位**：叶子值单独存；结构化数据（路线/物品栏）整棵子树作为一个 JSON blob 存，覆盖语义为整树替换（与 TOML `[hero]` 子键整表覆盖一致），不做逐元素合并
- **合并顺序**：TOML 链 → global → task → account → profile。实现上在 `_build` 完成后、`_apply_user_overrides` 位置替换为 DB 补丁应用
- **scope 用字符串编码而非多列**：扩展新维度（如未来的 hero 维度）不需改表结构
- `status='orphaned'` 标记失效补丁，永不自动删除

替代方案（已否决）：每补丁一行拆散结构化数据——破坏整树替换语义且无法 round-trip。

### 3. 英雄选择是方案的一等字段而非补丁

英雄选择存 `profiles.hero` 列（UI 下拉框），**不走补丁机制**——因为配置树顶层 `hero` 键是英雄配置本体，用补丁路径 `hero` 会与英雄配置节点碰撞。加载时沿用现有英雄替换逻辑（`core.py` 中 heroes.* 加载顺序替换），数据源从 user_configs 换成方案列。切换英雄自动连带英雄 TOML 链；英雄差异参数（如 `hero.shard.is_absorb`）走普通补丁路径（`hero.*` 树路径天然无冲突）。未来如需"同方案不同英雄不同路线"，可加 `hero:` scope 维度，现不实现。

### 4. Electron 桌面壳（而非 pywebview/纯浏览器/Qt）

用户已明确选择 Electron。理由记录：pywebview 依赖系统 WebView2（国内精简版 Win10 常缺失，版本碎片化不可控）；纯浏览器模式体验不及格；Qt 重写前端代价大且体积膨胀。Electron 体积代价（100+MB）可接受——配置器是独立分发物，不进现有任务 exe 的 7z 包。

架构要点：
- **配置核心是 UI 无关的纯 Python 库**（`config/store/`、`config/profiles/`、resolution 扩展），Electron 只负责壳
- Electron 主进程通过本地 HTTP（loopback 随机端口 + token）或 stdio 桥接调用内嵌 Python 进程（FastAPI）。首选：Electron 启动时 spawn 打包后的 Python 后端进程，监听 127.0.0.1 随机端口，前端 fetch
- Vue 前端复用 `src/GameBot/web/frontend` 继续演进，dev 环境浏览器直连 uvicorn 调试

### 4.5 前端组件库：Element Plus + icons-vue（而非手写图标/样式）

UI 组件与图标使用 Element Plus + @element-plus/icons-vue——项目现有 Web 前端即 Vue3 + Element Plus + Pinia 技术栈，延续同一依赖面；暗色主题用官方 `dark/css-vars` 叠加设计稿 CSS 变量定制。不引入第二个组件体系（Naive UI 等）。图标/折叠箭头/状态点等一律用图标库，不手写 unicode 符号。

### 5. Schema 自动生成替代硬编码表单

从 TOML 配置树推导：值的 Python 类型 → 表单控件类型；TOML 注释 → 字段说明；新增任务/字段自动可配。loader 需增强为**注释保留解析**（tomlkit 替换/补充现有解析，仅用于 schema 提取，不改写文件）。结构化字段（points/inventory/hero）由 path 命名约定映射到专用编辑器组件。

### 6. 升级与失效处理

- DB 在 `%LOCALAPPDATA%`，安装包内不含 DB，升级 = 替换程序文件
- `path_migrations.json` 随版本发布：`{"old.path": "new.path"}` 或 `{"old.path": null}`（删除），启动时按 DB 记录的 app_version 差量应用
- 启动时全量校验补丁（path 存在性 + 类型兼容），失效标记 orphaned，UI 置顶展示，永不静默删除
- 校验语义变更（同名不同义）无法自动检测——靠 CHANGELOG 提示 + 失效审查界面兜底

### 7. 任务启动集成

- 启动命令：`uv run python -m GameBot.runner.tasks.war3.jiubing2.<组>.<任务> <任务> --profile <方案名或id>`
- 加载流程：`load_task` 走完 TOML 链 → 应用方案补丁快照 → 快照随进程生命周期固定，运行中不回读 DB
- exe 入口：`config_select.py` 的方案选择窗口改为读 DB 方案列表；`_remap_user_cfg` 的键映射逻辑抽到 `config/system/` 公共模块
- 任务进程对 DB **只读**（启动时一次快照）；写入口只有配置器，规避多进程写竞争（SQLite WAL 模式兜底）

### 8. 迁移工具与旧机制移除

一次性脚本：读 `user_configs.json`（按 `_USER_KEY_ROUTES` 反解为 path）+ 扫描变体 TOML（解析 extends/hero 差异）→ 生成 accounts/profiles/overrides。原文件保留不动，用户核对无误后启用新体系。**不做新旧并行兼容**：迁移工具验证通过后，旧机制代码（`user_configs.json` 加载、`_USER_KEY_ROUTES`、变体 TOML 作为继承链节点加载）随本变更直接移除，避免双轨代码腐化；回滚靠 git 分支整体回退。

## Risks / Trade-offs

- [注释保留解析依赖 tomlkit 与现有 loader 行为分叉] → schema 提取单独走 tomlkit 只读路径，加载链路不动；两路径只对注释/类型元数据有差异，值语义一致有测试保障
- [语义变更类冲突无法自动检测] → 接受为固有局限；发版时在 CHANGELOG 明确标注，配置器启动校验报告兜底可见性
- [Electron 引入 Node 工具链，构建/分发复杂度上升] → 配置器独立分发，与现有 exe 7z 流程解耦；electron-builder 单独 CI 步骤
- [patch path 漂移（重构重命名后迁移表遗漏）] → 失效补丁 UI 展示 + 永不静默删除，用户可人工重新指定；路径重构本身是低频事件
- [用户直接改 TOML 出厂层后在 UI 看不懂继承关系] → UI 对 TOML 层只读展示，文档明确"出厂层归开发者、用户改一律走补丁"
- [迁移出错导致用户配置丢失] → 迁移工具只读原文件、入库结果提供人工核对报告；git 分支回退兜底

## Migration Plan

1. 先落地 config-store + config-resolution 核心库与单测（无 UI 也可验证）
2. 迁移工具把现有 user_configs.json/变体导入 DB，人工核对转换报告
3. 重写 web 后端（schema 自动生成 + 合并视图 API）+ 前端扩展
4. Electron 壳集成 + exe 分发流程
5. 移除旧机制代码（user_configs.json 加载/_USER_KEY_ROUTES/变体 TOML 加载），不保留并行路径
6. 回滚：每阶段独立可回退；DB 数据独立于代码，git 回退不影响用户数据

## Open Questions

- Electron 与 Python 后端的具体桥接方式（spawn 子进程 + loopback HTTP vs python-shell stdio）——实施时按原型验证决定，不影响架构分层
- schema 自动生成中"注释即说明"对存量 TOML 注释质量的依赖程度——实施时盘点，必要时补注释
- 配置器分发形态（独立安装包 vs 与任务 exe 同 7z 附带）——打包阶段决定
