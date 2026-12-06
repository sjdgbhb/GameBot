# Proposal: dual-column-navigation（配置 UI 双栏导航）

## Why

配置 UI 的导航目前是一棵单层竖菜单。任务数量持续膨胀（endless/patrol/fishing/atomic 系列、方案、未来的路线管理等入口），全部堆在一级菜单里会让侧栏越来越长、扫描困难。需要把模块级入口与模块内子项分离：一级是稳定少变的图标轨，子项下沉到二级面板。

## What Changes

- 导航改为**双栏结构**（VS Code 风格，用户已在 vue-pure-admin-max 双栏模式与 antd 折叠浮层之间明确选定本方案）：
  - 一级：窄图标轨，仅含模块级入口（任务、路线、设置等），图标 + 悬浮提示，常驻不收起
  - 二级：点中一级图标后展开的竖面板，展示该模块的子项（如任务列表、方案列表），可折叠收起为纯图标轨以腾出内容区宽度
- 任务子菜单全部移入二级面板，一级菜单不再直接罗列任务
- 路由与菜单数据驱动：新增模块只需注册菜单数据；任务/方案等动态子项由二级面板数据源生成，均不改布局组件

**不包含**：页面内容区布局（已在 config-ui-redesign 原型定稿）、菜单项的业务权限/可见性逻辑。

## Capabilities

### New Capabilities

- `config-ui-navigation`: 配置 UI 的双栏导航结构——一级图标轨 + 二级子项面板、面板折叠、菜单数据驱动注册

### Modified Capabilities

（无——`config-ui` 能力随 config-ui-redesign 尚未归档，本变更自建独立导航能力，归档后如重复可在后续合并）

## Impact

- **前端**：`src/GameBot/config_ui/frontend/` 的布局组件与路由菜单配置重写；vue-pure-admin-max 双栏模式为交互参照
- **后端**：无影响
- **环境**：仅主环境 .venv（纯前端改动），不触碰 .venv-dm，不涉及输入注入/截图约束
- **回滚思路**：纯前端布局改动，git 回退即可；无用户数据迁移负担
