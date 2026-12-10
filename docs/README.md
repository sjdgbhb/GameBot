# GameBot 文档中心

本目录是 GameBot 项目的文档入口。文档按「分层 + 按模块解耦」组织，目的是：

1. **迭代开发不影响其他模块** —— 每个模块有独立的文档卡片，明确职责边界和依赖关系
2. **vibecoding 顺畅省上下文** —— 开发某模块时，只需加载该模块卡片 + 架构总览，无需读全量文档
3. **把控架构、与 AI 对齐** —— 架构层提供全局视角，领域层提供项目背景，减少 AI 猜测

## 文档结构

```
docs/
├── README.md              ← 你在这里：文档总索引
│
├── architecture/          # 架构层 —— 全局视角，把控整体
│   ├── overview.md        #   架构总览：分层、数据流、双环境隔离、设计理由
│   └── module-map.md      #   模块依赖关系图 + 接口边界
│
├── modules/               # 模块层 —— 每个模块一份「上下文卡片」
│   ├── driver.md          #   大漠驱动层（驱动抽象 / RPC 桥接 / 桥接子进程）
│   ├── business.md        #   业务逻辑层（KK平台 / War3通用 / 九种兵器2）
│   ├── tasks.md           #   任务编排层（基类 / 原子任务 / 各类任务）
│   ├── planning.md        #   确定性规划层（目标/能力/计划/执行复核）
│   ├── inference.md       #   推理模块（OCR / 宝箱检测 / 战斗状态）
│   ├── config.md          #   配置系统（加载引擎 / 继承机制 / 配置文件）
│   ├── config-ui.md       #   配置器（FastAPI 后端 + Vue 前端 + Electron 壳）
│   └── utils.md           #   共享工具（日志 / 异常 / 文件IO / 资源管理）
│
├── domain/                # 领域知识层 —— 项目背景，与 AI 对齐
│   ├── game-mechanics.md  #   九种兵器2 游戏机制（任务/场景/英雄/系统）
│   ├── kk-platform.md     #   KK 平台窗口特性（layered/Qt/多开）
│   └── dm-plugin.md       #   大漠插件能力（COM/截图/找图找色/后台绑定）
│
├── guides/                # 开发指南层 —— how-to
│   ├── development.md     #   开发流程（环境/分支/提交/CI）
│   ├── new-task.md        #   新增任务模块
│   ├── new-hero.md        #   新增英雄配置
│   ├── train-model.md     #   训练 AI 模型
│   ├── project-organization.md # 项目组织与治理规范（结构/文档归属/AGENTS编写/GitHub）
│   ├── config-ui-design.md #   配置 UI 设计约定（活文档）
│   ├── multi-instance.md  #   多开单任务机制与用法（含实机踩坑）
│   ├── exe-packaging.md   #   EXE 打包规范与踩坑
│   └── troubleshooting.md #   常见问题与踩坑
│
├── templates/             # 跨项目复用模板（universal-project-governance.md 通用治理母版）
├── tasks/                 # 任务详细文档（已有，保留）
├── change_logs/           # 变更日志（已有，保留）
├── review_reports/        # 评审报告（已有，保留）
└── test_reports/          # 测试报告（已有，保留）
```

## 快速导航

### 我想了解项目整体架构
→ [架构总览](architecture/overview.md) → [模块依赖关系](architecture/module-map.md)

### 我要开发/修改某个模块
→ 在 [modules/](modules/) 找到对应模块卡片，阅读其职责、依赖、约定、禁忌

### 我需要理解游戏/平台/插件背景
→ [游戏机制](domain/game-mechanics.md) → [KK平台](domain/kk-platform.md) → [大漠插件](domain/dm-plugin.md)

### 我要新增功能
→ [新增任务](guides/new-task.md) → [新增英雄](guides/new-hero.md) → [训练模型](guides/train-model.md)

### 我要了解开发规范
→ [开发流程](guides/development.md) → [常见问题](guides/troubleshooting.md)

### 我要查看某个任务的详细流程
→ [任务文档](tasks/)

## 模块卡片阅读约定

每个模块卡片遵循统一结构：

| 小节 | 内容 |
|------|------|
| **职责** | 这个模块做什么，在架构中的角色 |
| **对外能力** | 向其他模块提供什么能力（自然语言描述） |
| **依赖关系** | 依赖哪些其他模块 / 外部组件 |
| **关键约束** | 线程安全、进程隔离、环境要求等需要注意的特性 |
| **配置约定** | 从哪里读配置、关键配置项语义 |
| **禁忌** | 不应该做什么、容易踩的坑 |
| **关联文档** | 相关的架构、领域、任务文档链接 |

> **原则**：模块卡片用自然语言描述职责和能力，不堆砌类名/方法签名/实现细节。
> 这样文档不会因源码重构而失效。具体实现请读源码。

## 文档维护原则

1. **模块卡片不写实现细节** —— 只写职责、能力、依赖、约定，不贴代码
2. **架构文档保持稳定** —— 反映设计意图，不随实现细节变动
3. **领域知识独立维护** —— 游戏机制/平台特性/插件能力单独成文，不混入模块文档
4. **变更记录在 change_logs/** —— 重大变更写变更日志，不直接改架构文档
