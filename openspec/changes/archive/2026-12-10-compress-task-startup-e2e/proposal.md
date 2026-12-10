# Proposal

## Why

钓鱼规划任务从进程启动到首个游戏操作实测约 15.2s，其中 5s 浮窗倒计时期间 CPU 空闲，随后才串行执行 dm_bridge 拉起、配置/世界模型加载与规划；同时 `EntityRegistry.load_all()` 因规划 schema 反复直接解析 scenes YAML，单次全量构建实测约 6.1s、840 次 YAML 解析调用中 820 次是重复解析。启动链路已经影响多开日常使用和无人值守节奏，现在需要把端到端启动时间压到 5~7s 量级。

## What Changes

- 建立任务启动分阶段计时与回归基准：覆盖进程冷启动/导入、浮窗倒计时、dm_bridge 就绪、配置加载、世界模型构建、窗口认领/绑定、首个游戏操作
- 重构钓鱼规划启动编排：把不触碰游戏窗口的初始化（dm_bridge 拉起、配置闭包加载、`EntityRegistry` 世界模型构建、候选计划生成、纯内存 OCR 客户端准备）与浮窗倒计时并行；倒计时仍作为任何窗口操作/输入注入前的安全闸门
- 为 YAML 读取增加按 `path + mtime + size` 失效的进程内缓存，并让规划 schema 的出厂锚点/标签目录复用同一解析结果或派生目录，消除 `load_all` 的重复解析
- 裁剪钓鱼规划入口的冷启动 import 链：将推理、旧钓鱼任务实现等重依赖改为按需加载；先做测量驱动的小步裁剪，不做大范围模块搬迁
- 明确不并行提前的部分：窗口认领、`prepare_game_window`、`bind_window`、`center_hero`、任何截图/OCR/输入注入仍在倒计时结束后执行
- 验收目标：钓鱼规划任务实机基准中，launch → 步骤1 `use_item` 日志时间差进入 5~7s 量级；若 import 裁剪收益不足，用实测数据决定是否保留后续裁剪项

## Capabilities

### New Capabilities

- `task-startup-performance`: 任务启动链路的安全闸门、窗口无关初始化并行化、启动分阶段计时、YAML 解析去重与钓鱼规划端到端启动性能验收

### Modified Capabilities

（无。本变更新增跨任务启动性能能力；不改变既有 `deterministic-planning` 的计划语义、窗口认领语义或多开隔离要求。）

## Impact

- **代码**：`runner/ui/float_window.py`、`runner/tasks/war3/jiubing2/others/fishing_planning.py`、`runner/planning/executor.py`、`config/system/yaml_io.py`、`config/system/planning_schema.py`、入口 import 链与相关单元/集成测试
- **配置**：优先复用现有 YAML 配置；如需开关或阈值，必须走配置文件，禁止硬编码
- **环境**：主要影响主环境 `.venv`；dm_bridge 仍只使用 `.venv-dm` 的 32 位 Python 与大漠 COM，不新增 `.venv-dm` 依赖，也不把 Web/OCR/AI 依赖安装进 `.venv-dm`
- **输入/截图约束**：并行化只覆盖窗口无关初始化；不触碰双环境隔离，不引入大漠 dx 截图，war3 截图仍统一 WGC，窗口输入仍在倒计时结束且 `bind_window` 上下文建立后发生
- **回滚**：并行启动编排与 YAML 缓存均按小步提交；异常时回退对应代码提交即可恢复现有串行启动，不需要数据迁移
