# 配置器（config_ui + config_server）

> 源码位置：`src/GameBot/config_ui/`（前端 + Electron）、`src/GameBot/config_server/`（后端）

## 职责

配置器是项目的「可视化配置与任务启动面板」，替代已移除的旧 web 配置端
（`src/GameBot/web/`，2026-12 随 config-ui-redesign 下线）。
用户通过它管理账号与方案、编辑任务配置（补丁形式落库）、启停任务，
不需要手动改任何文件。

三层形态：
- **后端**：FastAPI（config_server），读写用户配置库（SQLite），驱动 diff/落库引擎
- **前端**：Vue 3 + TypeScript（config_ui/frontend），pure-admin 风格双栏导航
- **壳**：Electron（config_ui/electron），主进程 spawn 后端子进程，整机分发

## 对外能力

### 后端 API（`/api`，loopback 随机端口 + 每启动随机 token）
- **方案 CRUD**：`/profiles` 列表/新建/删除/复制（复制含补丁）
- **编辑视图**：`/planview` 返回含补丁视图 + 无补丁基线双份（基线是保存 diff 的基准）
- **保存落库**：`POST /save`——diff 编辑视图 vs 基线 → 补丁写入/删除
  （写在原生持有该键的最深继承链节点；草稿值=基线值时删补丁而非写等值补丁）
- **失效补丁**：orphans 随 planview 返回；`POST /override/{id}/reassign` 改挂作用域
- **账号 CRUD**、**任务启停**（`/launch`，保存失败会中止启动）、**进程表**、**快照**

### 前端
- **玩家任务**：方案按任务类型分组（类型注册表驱动，11 种任务表单）；
  窄条折叠态 54px 分组一字+省略号、选中组高亮；新建/复制/删除方案
- **编辑表单**：圣痕/神碎/卡牌矩阵、物品栏、五格技能、路线编辑器（往返无损）、
  危险字段（bind_mode 等）修改前确认弹窗
- **账号管理/使用说明/系统设置** 模块

## 关键机制

### 分发与启动
- 构建链：前端 `npm run build` → PyInstaller 打 config_server（onefile，数据/前端产物入包）
  → electron-builder 出便携 exe；一键：`python exe/build_all.py --config-ui`
- Electron 主进程 spawn 后端：loopback 随机端口 + 随机 token（防本机蹭用）；
  前端从启动 URL 提取 token 后抹除地址栏痕迹，后续请求自动带头
- 浏览器直连开发模式（`python -m GameBot.config_server`）行为不变，无 token 要求

### 保存引擎语义
- diff 算法：dict 递归叶子、list 整体替换（对齐编辑粒度）；英雄段叶子级粒度
  （`hero.shard.use_index` 而非整树），与迁移产物同构
- 幂等：无编辑保存零写零删；冗余等值补丁保存时自动回收
- 序列化器/适配器双向无损：加载后零脏污（全 11 类型验证）

### 环境坑（踩过，勿再踩）
- windowed PyInstaller 下 `sys.stdout=None` 会让 uvicorn 挂死 → spec 用 console=True
  （spawn 侧隐藏窗口）
- 机器若存在 `ELECTRON_RUN_AS_NODE` 环境污染，electron 退化为纯 node——dev 启动器已清洗
- 中文 exe 文件名在无 BOM 脚本下乱码 → productName 用 ASCII

## 关键约束

- ❌ 禁止在布局组件里硬编码模块/任务——按注册表渲染（详见
  [配置 UI 设计约定](../guides/config-ui-design.md)，改 UI 前必读并同步更新）
- ❌ 不要在后端代码中包含任务执行逻辑（通过子进程启动任务模块）
- ❌ 测试数据纪律：验证编辑后必须还原 DB，不留测试污染

## 关联文档

- [配置系统](config.md) —— 补丁/方案在合并链中的位置
- [配置 UI 设计约定](../guides/config-ui-design.md) —— 交互与布局活文档
- [多开单任务机制](../guides/multi-instance.md) —— 方案多开用法
- [架构总览](../architecture/overview.md) —— 配置器在入口体系中的位置
