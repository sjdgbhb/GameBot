# Design

## Context

`config_ui/frontend`（Vue 3 + Naive UI）当前为单层竖菜单布局。交互参照已选定：vue-pure-admin-max 的"左侧双栏菜单模式"（https://pure-admin.github.io/vue-pure-admin-max/ ）与 VS Code 的 Activity Bar + Side Bar 形态。备选方案 antd 单层侧栏折叠浮层（`inlineCollapsed`）已被用户否决——任务多、切换频繁，浮层每次悬停扫描成本高。

## Goals / Non-Goals

**Goals:**
- 一级图标轨 + 二级面板双栏布局，面板可折叠且状态记忆
- 菜单数据驱动，新增模块/任务零布局改动

**Non-Goals:**
- 内容区页面布局（属 config-ui-redesign 已定稿原型）
- 路由结构大改——仅菜单层重组，现有页面路由尽量保持

## Decisions

### 1. 自研轻量双栏而非引入 admin 模板

vue-pure-admin-max 只作交互参照，不引入其框架——项目是 Naive UI 技术栈且布局需求单一（两栏+折叠），用 `n-layout-sider` 双嵌套或 flex 两列自研成本低于嫁接模板。图标用已有的 `@vicons/ionicons5`。

### 2. 一级图标轨不设折叠态，二级面板折叠为窄条

方案 B 的本质就是"图标轨即常态"，不存在方案 A 的收起/展开双状态；可折叠的是**二级面板**。最终交互按 pure-admin 定稿：折叠后二级面板收缩为 54px 窄条，分组名以一字加省略号呈现、子项隐藏、选中组保留高亮；折叠状态存 localStorage（与前端现有持久化习惯一致），点击折叠控件或一级图标可重新展开。

### 3. 菜单注册表为纯数据模块，动态子项走面板数据源

`src/menus.ts` 导出模块注册表：`[{ key, icon, title, panel }]`。布局组件按注册表渲染一级图标轨并选择二级面板类型；任务/方案等动态子项不写入注册表，而是由模块声明的数据源（如 `panel: 'plans'`）经面板组件异步填充。这样新增模块只需加一条注册，新增任务/方案进入后端数据源后自动出现在二级面板；未来"路线"模块（add-route-management）上线也只需加一条模块注册。

## Risks / Trade-offs

- [窄屏下双栏占宽] → 二级面板可折叠已覆盖；1400px 以下内容区收窄为单列是内容区既有规则，与导航正交
- [动态任务子项与静态注册表的职责边界模糊] → 注册表只声明结构，动态数据由面板层填充，实施时在任务 2.2 明确

## Migration Plan

纯前端重构，灰度无必要：分支开发 → 视觉走查（对照 VS Code/pure-admin 交互）→ 合入。无用户数据迁移。
