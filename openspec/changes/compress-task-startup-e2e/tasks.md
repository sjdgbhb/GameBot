# Tasks

## 1. YAML 解析去重

- [x] 1.1 在 `src/GameBot/config/system/yaml_io.py` 实现线程安全的 YAML 进程内缓存（路径键、`mtime_ns + size` 失效、命中/写入均防污染深拷贝，并提供测试用清理接口）；验证新增单测覆盖“未变文件只解析一次、调用方修改返回值不污染缓存、文件修改后重新解析”
- [x] 1.2 将 `planning_schema.py` 的出厂锚点引用与标签扫描合并为单遍目录构建，并统一走 `load_yaml` 缓存；验证 `tests/unit/test_planning_schema.py` 通过，非法位置/标签仍产生原有错误
- [x] 1.3 为 `EntityRegistry.load_all()` 增加解析次数回归测试或诊断脚本；验证同一 fresh 进程内每个 scenes YAML 实际解析不超过 1 次，并记录首次 `load_all` 优化前后耗时（暖缓存预期降至 1s 内，若超出须在任务结果中说明数据）

## 2. 启动分阶段计时

- [x] 2.1 新增轻量启动计时工具（无新依赖）：支持从 `GAMEBOT_LAUNCH_TS` 读取 launch 零点、直接 CLI 时回退到入口时间、按阶段记录 wall-clock/perf_counter 并输出 summary；验证单测覆盖注入时间、回退路径和阶段耗时计算
- [x] 2.2 在 Web launcher 启动子进程时注入 `GAMEBOT_LAUNCH_TS` 环境变量且不改变既有命令行/日志文件行为；验证 mock `subprocess.Popen` 单测检查 env、cmd、cwd 与 stdout 重定向
- [x] 2.3 在钓鱼规划入口、warmup、执行器和浮窗倒计时边界接入阶段打点后输出 startup summary；验证 mock 单测至少覆盖 `config_loaded`、`dm_bridge_ready`、`facts_ready`、`plan_ready`、`countdown_done`、`prepare_window_done`、`bind_enter`、`first_game_action` 的记录顺序

## 3. 浮窗 warmup 编排

- [x] 3.1 扩展 `run_with_float_window`：新增可选 `warmup_func` / `warmup_cleanup`，浮窗启动时立即运行 warmup，倒计时结束后任务线程等待 warmup 结果并将其传给任务函数；验证未传 warmup 的既有调用路径行为不变
- [x] 3.2 实现 warmup 完成屏障、异常传播与停止清理：warmup 失败不执行任务、倒计时期间停止不进入任务且清理已启动资源；验证 mock 单测覆盖成功、失败、倒计时内停止三类分支
- [x] 3.3 为安全闸门写回归测试：用 mock 标记窗口认领/绑定/输入/截图调用，验证 countdown 完成前即使 warmup 已完成也没有任何窗口相关调用，countdown 完整结束后才进入任务函数

## 4. 钓鱼规划准备/运行分离

- [x] 4.1 重构 `FishingPlanningTask`：新增准备阶段接口，产出共享的 `plan + facts`，`run()` 可接受准备结果并保持无准备结果时的兼容路径；验证 `tests/unit/test_planning_executor.py` 通过，新增断言确认 prepared run 不重复 `build_plan()` 或重复首次 `EntityRegistry.load_all()`
- [x] 4.2 改造钓鱼规划入口：将 `FishingPlanningTask`、`LocalInferenceClient` 等重依赖移入 warmup 线程，在 warmup 内构造任务、启动 dm_bridge、加载世界模型并生成候选计划；验证 mock 实机边界测试确认 countdown 前没有 `prepare_game_window`/`bind_window`/`center_hero` 调用，countdown 后复用同一 task/plan/facts
- [x] 4.3 保持 OCR 按需预热语义不变：只在使用 `needs_ocr` 能力的计划中预热，且预热不提前触碰窗口；验证现有 OCR prewarm 单测通过

## 5. 隔离、import 评估与离线回归

- [x] 5.1 增加配置缓存隔离测试：两个不同用户层上下文读取同一 YAML 时，raw YAML 缓存复用不把补丁、账号或方案数据串入另一上下文；验证相关单测通过
- [x] 5.2 对比优化前后 `python -X importtime` 与 startup trace，决定是否继续在 `runner/business/base.py`、`inference/__init__.py` 或钓鱼能力模块做懒加载裁剪；验证决策有实测数据支撑，若实施裁剪则 `tests/unit/test_inference.py`、executor 单测和 importtime 均通过/改善
- [x] 5.3 全量离线回归：`uv run pytest`、`uv run pytest tests/integration`、`uv run ruff check src tests`、`uv run python -m GameBot.config lint` 通过；若存在既存失败，必须确认非本变更引入并记录证据

## 6. 实机验收

- [x] 6.1 需游戏窗口：在用户明确确认实机环境后，按钓鱼规划基准启动任务并采集 startup summary；验证浮窗 5s 倒计时完整执行、倒计时前无窗口操作、launch → 步骤1 `use_item` 日志时间差不超过 7s（2026-12-10 实机：countdown_done=+5.305s，prepare_window_done=+5.385s，first_game_action=+6.797s）
- [x] 6.2 需游戏窗口：若 6.1 未达标，根据 trace 中最高耗时阶段实施一项最小范围修复并复测；验证复测数据进入 5~7s 量级，或将无法达标的具体外部瓶颈与数据提交给用户决策（首轮 8.548s → 经三轮最小修复后 6.797s：bind_delay 1.5→0.5s、旅行物品首步跳过冗余 center_hero、候选窗口枚举改本地只读 Win32 枚举、完整任务配置闭包移入 warmup）
