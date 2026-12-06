# Tasks

## 1. 公共状态与 -rw 验证

- [x] 1.1 实现 `AtomicTaskState` 与 `TaskPopupInspector`，覆盖接取/进行中/目标完成/提交状态和任务名、进度匹配；验证：`tests/unit/test_atomic_state_machine.py` 通过
- [x] 1.2 将单原子任务接取改为 `-rw` 接取前后验证，移除放弃重接；验证：原子状态机单测通过且无 `already_accepted/abandon` 运行路径
- [x] 1.3 将单原子循环改为成功提交计数，失败不消耗目标次数；验证：`tests/unit/test_base_task.py` 通过

## 2. 执行间隔与首杀点

- [x] 2.1 在毒蛇、小炎蛇、迅猛野兽、城门骚扰及刷装备路线按用途标记唯一 `first_kill`；验证：真实配置加载后路线标记符合用途且 lint 通过
- [x] 2.2 在开始执行第一个杀怪点时记录 `interval_start_at`，完成提示中断不得改写起点；验证：`TestAtomicFirstKillTiming` 通过
- [x] 2.3 在九兵公共配置定义 `respawn_time`（normal 60 / elite 120 / boss 300），原子任务只声明 `respawn_type`；验证：配置 lint、真实配置抽查与公共表单元测试通过
- [x] 2.4 配置注入时强制原子任务路线唯一 `first_kill`；验证：`tests/unit/test_route_references.py` 新增正负用例通过

## 3. 多原子动态编排

- [x] 3.1 删除 `personal`/`snake_egg` 路线实体副本，蛇蛋改引用共享 `venomous_snake`；验证：`tests/integration/test_personal_route_composition.py` 通过
- [x] 3.2 在 `personal.toml` 显式配置 `route_segments`（route + tasks + 顺序），运行层只按配置组合路线：去中间返程、交界点去重、共享路线同步计时；验证：`tests/unit/test_multi_atomic_route_composition.py` 通过
- [x] 3.3 将 `MultiAtomicLoopTask` 改为状态同步 → 按需接取 → 组合路线 → 逐任务提交验证；验证：原子状态机与路线组合测试通过
- [x] 3.4 小炎蛇前置仍在毒蛇经 `-rw` 确认提交后解锁，已遗留接取的小炎蛇继续完成；验证：状态机单测覆盖

## 4. 配置 UI、文档与总验证

- [x] 4.1 执行路线编辑器增加“首杀点”开关并保留/序列化 `first_kill`；验证：配置 UI 前端 `npm run build` 通过
- [x] 4.2 更新原子任务、成就任务、配置系统、配置 UI 文档与任务注释；验证：无 `kill_start_point/cooldown_start/route_complete_timeout` 等旧规则残留（历史 change_log 除外）
- [x] 4.3 重新导出配置快照；验证：`python -m GameBot.config_ui.snapshot` 成功且快照含 `first_kill`、公共 `respawn_time` 表与 `respawn_type`
- [x] 4.4 全量自动验证；验证：`uv run python -m GameBot.config lint`、`uv run pytest tests/unit tests/integration -q`、配置 UI `npm run build` 全部通过
- [ ] 4.5 实机回归（需游戏窗口，必须用户明确授权）：验证 `-rw` 弹窗开关与 OCR、毒蛇/蛇蛋共享路线、小炎蛇前置与 300 秒间隔、提交失败不计数
