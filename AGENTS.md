# GameBot 项目规则

> 本文件只放 **AI 每次会话必须无条件遵守的公共规则**。
> 场景特定知识一律在 [docs/](docs/README.md)——何时需要读什么，见"专题入口"。
> 本文件的编写规范见 [项目组织与治理规范](docs/guides/project-organization.md) §4。

## 语言规则
- 始终使用简体中文回答
- 代码注释、文档和说明使用中文；技术术语可保留英文但需提供中文解释
- 变量名、函数名等代码标识符使用英文

## 项目概述
GameBot — 魔兽争霸3 RPG地图"九种兵器2"的 Python 自动化脚本系统（含 Web 配置端）。
- 平台：仅 Windows（pywin32、COM 对象、Windows API）
- 包管理：uv（pyproject.toml，uv_build 后端）
- 核心依赖：大漠插件 (DmPlugin) — Windows COM 自动化库（仅 32 位 Python 3.8 可用）

## 双环境隔离（核心约束）
- **主环境 Python 3.12（.venv）**：Web 服务器、全部业务逻辑、OCR/AI 推理（进程内）、模型训练
- **大漠桥接环境 Python 3.8 32位（.venv-dm）**：仅 dm_bridge 子进程使用，大漠 COM 要求
- **禁止在 .venv-dm 安装** Web/OCR/AI 依赖（fastapi、onnxruntime、rapidocr 等）
- **禁止手动安装依赖**：不得用 `pip install` / `uv pip install` 直接装包，一律用 `uv add`（或 `uv add --group`）声明进 pyproject.toml——手动安装的包不进 lockfile，`uv sync` 严格对齐时会被移除，且 CI 全新环境会因缺依赖失败（教训：tomlkit/pyinstaller 事故，2026-12-06）
- 跨环境调用：主环境通过 dm_bridge 子进程调用大漠 COM，推理在主进程内直接执行
- 详见 [架构总览](docs/architecture/overview.md) → 双环境隔离

## 编码规范
- 配置值不要硬编码在代码中，应从 YAML 配置文件读取
- 物品快捷键从英雄配置的 `inventory` 列表获取，不要硬编码
- 代码引用物品用 `ItemTable` key（如 `ItemTable.from_cfg(cfg).item_id("pet_food")`），禁止写数字 id
- 修改代码前先阅读相关配置文件和业务层代码
- 遵循现有 YAML 配置继承机制；任务代码取自身参数用 `get_task_view(cfg, task_name)`（旧 `cfg["task"]` 已废弃）
- YAML 列表条目统一使用缩进块序列；短坐标对可用 flow 风格（如 `coords: [302, 897]`），嵌套结构保持缩进清晰、不写成单行巨型 flow
- 新增任务模块时在 `src/GameBot/config/data/war3/jiubing2/tasks/` 下创建对应 YAML 配置（可用 `python -m GameBot.config new <任务名>` 生成模板）
- 详见 [配置系统](docs/modules/config.md) → 配置调用规范

## 实机测试规则
- 涉及实机测试（游戏/KK 窗口操作、大漠绑定、点击输入等）前，必须先由用户确认实机环境已搭好
- 禁止未经用户允许自动跑实机测试

## GitHub 规则
- dev/main 分支受保护：合入必须走 PR，直接 push 会被仓库规则拒绝
- **dev 和 main 的 PR 合并永远由用户本人在网页端手动操作，AI 只能创建 PR**——即使用户在计划中列出"合并到 dev/main"步骤或口头同意，也绝不执行 `gh pr merge` 或任何等效操作（教训：2026-12-08 hotfix 同步时误将用户确认流程当作授权，擅自合并了 PR #25）
- **服务端硬门禁（2026-12-08 建立）**：本机 gh/git 一律以机器账号 `sjdgbhb-bot` 认证（GameBot 协作者，write 权限）；仓库已公开，dev/main ruleset 要求 PR 至少 1 个审批——bot 作为 PR 作者无法自审，合并被 GitHub 服务端拒绝，不依赖 AI 自觉。**禁止切换回用户本人账号执行 GitHub 操作**；用户本人在本机的推送同样走 bot 凭证属预期行为
- push 本身也需用户明确要求才执行
- **shell 命令统一用 PowerShell，禁止使用 `bash`**：本机 bash 入口实为 WSL Ubuntu 24.04（用户 test，HOME=/home/test，Linux 版 git），读不到 `C:\Users\admin\.gitconfig`（LFS filter、提交身份），且跨文件系统操作仓库——用 bash 执行 `git add` 会把 LFS 大文件实体（100MB+ onnx）直接提交进库并产生行尾噪音；其他工具也可能因 HOME 错误读到错误配置
  - **强制机制**：`.devin/hooks.v1.json` 挂了 PreToolUse 钩子 `.devin/hooks/force-powershell.ps1`——未指定 `shell_flavor` 的 exec 调用会被透明改写为 powershell，显式用 bash/zsh/fish 会被直接阻断；该钩子随 `.devin/` 入库，新会话自动生效（hook 配置在会话启动时加载，不热重载）
  - 注意：hook command 中脚本路径写死了 `D:\GameBot`，项目目录搬家需同步修改；hook 失效属于静默退化（报错不阻断操作），不能因此放松手动遵守
  - Windows 坑：PowerShell 5.x 把无 BOM 的 `.ps1` 当 ANSI 读，脚本含中文会直接解析失败——`.ps1` 文件必须存 UTF-8 BOM 或用纯英文
- 详见 [项目组织与治理规范](docs/guides/project-organization.md) §5

## OpenSpec（规格驱动开发）
本项目已集成 OpenSpec（`openspec/` 为产物目录，core profile 6 个工作流 `/opsx-*`）。
与本文互补：本文是常驻规则，OpenSpec 是按需工作流；生成的 spec/tasks 仍须遵守本文所有规则。

## 专题入口（需要时才读，不必 preload）

| 何时 | 读什么 |
|------|--------|
| 了解架构/模块依赖 | [架构总览](docs/architecture/overview.md) + [模块卡片](docs/modules/) |
| 理解游戏背景 | [游戏机制](docs/domain/game-mechanics.md) |
| 项目结构/文档归属/治理规范 | [项目组织与治理规范](docs/guides/project-organization.md) |
| 改配置 UI | [配置 UI 设计约定](docs/guides/config-ui-design.md)（活文档，必读并同步更新） |
| 多开/窗口认领/方案配置/读图期 | [多开单任务机制](docs/guides/multi-instance.md)——**认领失败必须终止任务、读图期禁操作 war3 窗口** |
| EXE 打包/发版 | [EXE 打包规范](docs/guides/exe-packaging.md) |
| 窗口绑定/截图/输入注入 | [大漠插件](docs/domain/dm-plugin.md) + [driver 模块卡片](docs/modules/driver.md)——**禁止大漠 dx 截图，统一 WGC** |
| KK 平台窗口操作 | [KK 平台特性](docs/domain/kk-platform.md)（Layered 刷新/进程归属） |
| 新增任务/英雄/开发流程 | [开发指南](docs/guides/) |
