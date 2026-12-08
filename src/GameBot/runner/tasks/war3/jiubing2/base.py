"""
任务基类 — 循环执行原子任务的通用逻辑。

分层设计：
- 原子任务（tasks/atomic/*）为最底层任务，可被其他任务复用；
- 个人任务成就、声望任务（黑石城/森之城）、升级圣痕等均为原子任务的下游、
  彼此同一层级，都继承 AtomicLoopTask 复用"装配公共对象 + 循环执行原子任务"的逻辑。
"""

from __future__ import annotations

import copy
import math
import time

from GameBot.config import ConfigurationError, get_task_view, resolve_bind_cfg
from GameBot.inference import get_inference_client
from GameBot.runner import create_dm_client
from GameBot.runner.business.war3 import TextMonitor, War3Business
from GameBot.runner.business.war3.jiubing2 import CombatHelper, GameUI, NearbyCleaner, SceneNavigator
from GameBot.runner.tasks.war3.jiubing2.atomic import ATOMIC_TASK_REGISTRY
from GameBot.runner.tasks.war3.jiubing2.atomic.state import AtomicTaskState, TaskPopupInspector
from GameBot.runner.tasks.war3.jiubing2.route_composition import compose_atomic_route_points
from GameBot.utils import StopTaskError, logger
from GameBot.utils.exception_handler import DmError

# 原子任务中预期可能发生的运行时异常（如 COM 调用失败、OCR 超时等），
# 捕获后记为失败并继续下一轮；编程错误（KeyError/TypeError 等）不在此列，直接抛出
_ATOMIC_RETRYABLE_EXC = (DmError, RuntimeError, TimeoutError, OSError)


class _AnyEvent:
    def __init__(self, *events):
        self._events = [e for e in events if e is not None]

    def is_set(self) -> bool:
        return any(e.is_set() for e in self._events)

    def wait(self, timeout: float = None) -> bool:
        if not self._events:
            if timeout is not None:
                time.sleep(timeout)
            return False
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            if self.is_set():
                return True
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                time.sleep(min(0.1, remaining))
            else:
                time.sleep(0.1)


def _atomic_respawn_seconds(full_cfg: dict, atomic_cfg: dict) -> float:
    """按原子任务的怪物类型读取九兵公共刷新间隔。

    60/120/300 等秒数是游戏公共规则，集中在 war3.jiubing2.respawn_time；
    任务配置只声明 respawn_type。类型或公共表缺失属于配置错误，不能静默按 0 处理。
    """
    respawn_type = atomic_cfg.get("respawn_type")
    table = full_cfg.get("war3", {}).get("jiubing2", {}).get("respawn_time", {})
    if not isinstance(respawn_type, str) or respawn_type not in table:
        raise ConfigurationError(
            f"原子任务 respawn_type={respawn_type!r} 未在 war3.jiubing2.respawn_time 公共刷新表中定义"
        )
    return float(table[respawn_type])


class AtomicLoopTask:
    """循环执行某个原子任务直至完成指定次数的基类。

    子类需指定类属性：
    - atomic_task_cls：原子任务类（构造签名同 GateHarassmentTask/SwiftBeastTask）
    - atomic_name：原子任务显示名（用于日志）
    - task_config_path：本任务在 cfg 中的路径元组，如 ("war3", "jiubing2", "tasks", "achievements", "personal")
    - atomic_config_path：原子任务在 cfg 中的路径元组，如 ("war3", "jiubing2", "tasks", "atomic", "blackstone_gate_harassment")
    """

    atomic_task_cls = None  # 原子任务类（子类必须指定）
    atomic_name = "原子任务"  # 原子任务显示名（用于日志）
    task_config_path = None  # 本任务配置在 cfg 中的路径（子类必须指定）
    atomic_config_path = None  # 原子任务配置在 cfg 中的路径（子类必须指定）
    parent_config_path = None  # 编排父级配置路径；None 时按 task_config_path 上一级推导

    def __init__(self, cfg: dict, task_name: str = ""):
        """
        :param cfg: 任务依赖闭包配置（load_task 结果，含 war3/hero/game/prompt_text 等）
        :param task_name: 变体任务全名（如 war3.jiubing2.tasks.others.upgrade_stigmata_善木木）；
            非空时本任务配置走 get_task_view 沿 extends 链合并（变体节点不在 task_config_path 上），
            为空则按 task_config_path 直接取节点
        """
        self.full_cfg = cfg
        self.cfg = get_task_view(cfg, task_name) if task_name else self._get_nested(cfg, self.task_config_path)
        # 编排任务可在自身配置中声明 atomic_task/route，替换“机会来源/声望来源”原子任务。
        # 类属性仍作为缺省值，保证旧配置兼容；显式配置必须已加入任务 extends 闭包。
        selection = self._atomic_selection()
        atomic_key = selection.get("atomic_task") if isinstance(selection, dict) else None
        if atomic_key:
            task_cls = ATOMIC_TASK_REGISTRY.get(atomic_key)
            if task_cls is None:
                raise ConfigurationError(f"未注册的原子任务：{atomic_key}")
            self.atomic_task_cls = task_cls
            self.atomic_config_path = ("war3", "jiubing2", "tasks", "atomic", atomic_key)
        self.atomic_cfg = self._get_nested(cfg, self.atomic_config_path)
        if atomic_key:
            if not self.atomic_cfg:
                raise ConfigurationError(
                    f"原子任务 '{atomic_key}' 未加入当前任务 extends 闭包；请在编排任务 YAML 中补充 extends"
                )
            self.atomic_name = self.atomic_cfg.get("name", atomic_key)
        self._apply_atomic_route_override(selection)
        # 父级配置（编排子表 fallback 用，如 daily_reputation.orchestration.blackstone → daily_reputation）
        parent_path = self.parent_config_path or (
            self.task_config_path[:-1] if self.task_config_path and len(self.task_config_path) > 1 else None
        )
        self._parent_cfg = self._get_nested(cfg, parent_path) if parent_path else {}

        # 公共对象装配（配置均来自任务依赖闭包，不再读全局 config）
        self.dm = create_dm_client()
        war3_cfg = cfg.get("war3", {})
        hero_cfg = cfg.get("hero", {})

        self.war3 = War3Business(self.dm, war3_cfg)
        # 多开认领：本任务段或父级段配置的 target_player（如 daily_reputation → blackstone 继承）
        self.war3.target_player = self.cfg.get("target_player", self._parent_cfg.get("target_player", ""))
        self.war3.task_name = task_name
        self.ui = GameUI(self.dm, war3_cfg, hero_cfg, cfg, self.war3)
        self.combat = CombatHelper(self.dm, war3_cfg, hero_cfg, cfg, self.war3)
        # 场景导航器：跨层原子任务（return_mode=navigate）回程交任务用；构造无副作用
        self.navigator = SceneNavigator(self.dm, war3_cfg, hero_cfg, cfg, self.war3, self.ui)
        self.war3_cfg = war3_cfg

        # 概率清理英雄附近物品（开关 + 概率由配置控制，<=0 表示禁用）
        # 子表未配置时 fallback 到父级（如 daily_reputation.blackstone → daily_reputation）
        clear_nearby_probability = self.cfg.get(
            "clear_nearby_probability", self._parent_cfg.get("clear_nearby_probability", 0)
        )
        self.nearby_cleaner = (
            NearbyCleaner(
                self.war3,
                cfg.get("war3", {}).get("jiubing2", {}).get("command", {}),
                probability=clear_nearby_probability,
            )
            if clear_nearby_probability > 0
            else None
        )

        # 单原子循环跨轮次保持的任务状态（接取/提交/间隔起点）
        self._atomic_state = AtomicTaskState()
        # 停止信号（由 run(stop_event) 传入）
        self._stop_event = None

    @staticmethod
    def _get_nested(cfg: dict, path):
        """按路径元组从 cfg 中提取嵌套配置。"""
        if path is None:
            return {}
        node = cfg
        for key in path:
            node = node.get(key, {})
        return node

    def _atomic_selection(self) -> dict:
        """返回原子任务选择配置。

        声望编排直接写在城市节点（orchestration.blackstone/forest）；
        升级圣痕等复合任务写在 opportunity 子表，避免与自身路线配置混淆。
        """
        opportunity = self.cfg.get("opportunity")
        if isinstance(opportunity, dict):
            return opportunity
        return self.cfg if isinstance(self.cfg, dict) else {}

    def _apply_atomic_route_override(self, selection: dict) -> None:
        """用编排层显式 route 覆盖原子任务默认路线。

        route 引用由配置引擎在同节点注入 points；这里只消费注入结果，不直接访问路线库。
        原子任务间隔依赖首个杀怪点标记，因此覆盖路线必须且只能有一个 first_kill 点。
        """
        if not isinstance(selection, dict):
            return
        route_id = selection.get("route")
        if not route_id:
            return
        points = selection.get("points")
        if not isinstance(points, list) or not points:
            raise ConfigurationError(f"原子任务路线 '{route_id}' 未注入 points；请检查路线引用")
        markers = [pt for pt in points if isinstance(pt, dict) and pt.get("first_kill")]
        if len(markers) != 1:
            raise ConfigurationError(
                f"原子任务路线 '{route_id}' 必须且只能有一个 first_kill = true 点，实际 {len(markers)} 个"
            )
        self.atomic_cfg = copy.deepcopy(self.atomic_cfg)
        self.atomic_cfg["route"] = route_id
        self.atomic_cfg["points"] = copy.deepcopy(points)

    # ── 子类可覆写的钩子 ──────────────────────────────────

    @property
    def task_name(self) -> str:
        """任务显示名（用于日志）。"""
        return self.cfg.get("name", "任务")

    def _effective_times(self) -> int:
        """实际需要执行原子任务的次数。"""
        return int(self.cfg.get("loop", {}).get("count", 1))

    # ── 主流程 ──────────────────────────────────────────

    def run(self, stop_event=None, progress_lines_callback=None):
        """主流程：计算轮数 → 绑定窗口 → 循环执行原子任务。

        :param stop_event: 可选的 threading.Event，设置时中断任务循环
        :param progress_lines_callback: 可选的多行进度回调，接收 List[str]
        """
        self._stop_event = stop_event
        self._progress_lines = progress_lines_callback
        times = self._effective_times()
        loop_interval = self.cfg.get("loop", {}).get("interval", 1.5)
        logger.info(f"{self.task_name}目标次数：{times}（通过{self.atomic_name}任务完成）")

        hwnd = self.war3.prepare_game_window()
        if not hwnd:
            logger.error("未找到 war3 窗口")
            return

        with self.dm.bind_window(hwnd, bind_cfg=resolve_bind_cfg(self.war3_cfg)):
            # 预热 OCR 子进程（启动 + 加载 OCR 模型，约数秒），
            # 避免首次 wait_for_text 时占用超时
            get_inference_client(load_chest=False, load_combat=False)
            # 启动持续文字监测线程（整段脚本运行期间常驻，提升检测实时性）
            monitor = self._make_monitor(hwnd)
            try:
                done = self._run_loop(times, loop_interval, monitor)
            finally:
                if monitor is not None:
                    monitor.stop()

        logger.info(f"{self.task_name}结束：目标 {times} 次，成功 {done} 次")

    def _interruptible_sleep(self, seconds: float):
        """可被停止信号中断的 sleep，检测到停止时抛出 StopTaskError。"""
        if self._stop_event is not None:
            if self._stop_event.wait(seconds):
                raise StopTaskError("用户请求停止任务")
        else:
            time.sleep(seconds)

    def _make_monitor(self, hwnd: int):
        """创建持续文字监测器；子类可覆写返回 None 以禁用。"""
        atomic_task_cfg = self.full_cfg.get("war3", {}).get("jiubing2", {}).get("atomic_task", {})
        interval = atomic_task_cfg.get("monitor_interval", 0.2)
        # 监测线程截图出错 → set stop_event 让主线程尽快中断，异常由 monitor.stop() 抛出
        monitor = TextMonitor(
            self.war3,
            self.full_cfg.get("war3", {}).get("jiubing2", {}).get("prompt_text"),
            interval=interval,
            on_error=self._on_monitor_error,
        )
        monitor.start(hwnd)
        return monitor

    def _on_monitor_error(self, _exc: BaseException):
        if self._stop_event is not None:
            self._stop_event.set()

    def _run_loop(self, times: int, loop_interval: float, monitor=None) -> int:
        """循环执行原子任务，直到成功提交次数达到目标；失败尝试不计数。"""
        done = 0
        attempt = 0
        while done < times:
            attempt += 1
            interval_wait = self._atomic_interval_remaining()
            if interval_wait > 0:
                logger.info(f"等待{self.atomic_name}任务执行间隔 {interval_wait:.0f}s")
                self._interruptible_sleep(interval_wait)

            logger.info(f"===== 第 {attempt} 次尝试{self.atomic_name}任务（已成功 {done}/{times}）=====")
            try:
                ok = self._run_one_atomic(monitor=monitor)
            except StopTaskError:
                if monitor is not None and monitor.error is not None:
                    raise monitor.error
                logger.info("用户请求停止，终止循环")
                break

            if ok:
                done += 1
                logger.info(f"本次完成（累计成功 {done}/{times}）")
                self._report_progress(done, times)
            else:
                logger.warning("本次未成功，不计数，按任务执行间隔等待后重试")

            if done < times and self._atomic_interval_remaining() <= 0:
                self._interruptible_sleep(loop_interval)

        return done

    def _atomic_interval_remaining(self) -> float:
        """距离下次允许执行第一个杀怪点还需等待的秒数；首次执行或仅补提交为 0。"""
        if self._atomic_state.objective_complete:
            return 0.0
        respawn = _atomic_respawn_seconds(self.full_cfg, self.atomic_cfg)
        start = self._atomic_state.interval_start_at
        if respawn <= 0 or start is None:
            return 0.0
        return max(0.0, respawn - (time.time() - start))

    def _report_progress(self, done: int, times: int):
        """子类可覆写：报告进度到浮窗（每次原子任务成功后调用）。"""
        pass

    def _run_one_atomic(self, walk_time=None, monitor=None) -> bool:
        """执行一次原子任务，返回是否成功。

        :param walk_time: 走到任务 NPC 的等待时间覆盖（None 用 npc 配置 time）。
        :param monitor: 持续文字监测器（None 时回退到起停式 watcher）。
        """
        task = self.atomic_task_cls(
            self.dm,
            self.war3,
            self.ui,
            self.combat,
            self.atomic_cfg,
            walk_time=walk_time,
            monitor=monitor,
            nearby_cleaner=self.nearby_cleaner,
            state=self._atomic_state,
            navigator=self.navigator,
        )
        try:
            return task.run(stop_event=self._stop_event)
        except _ATOMIC_RETRYABLE_EXC as e:
            logger.error(f"{self.atomic_name}任务异常：{e}")
            return False


class ReputationTask(AtomicLoopTask):
    """声望任务基类 — 按声望上限/每次收益反推需要完成的原子任务次数。"""

    def _effective_times(self) -> int:
        target = self.cfg.get("target_reputation", 150)
        per_run = self.cfg.get("reputation_per_run", 5)
        times = math.ceil(target / per_run)
        logger.info(f"每日声望上限 {target}，每次{self.atomic_name} +{per_run}，需完成 {times} 次")
        return times

    def _report_progress(self, done: int, times: int):
        """报告声望进度到浮窗：只更新本任务对应行，保留其他行不变。"""
        if self._progress_lines is None:
            return
        per_run = self.cfg.get("reputation_per_run", 5)
        target = self.cfg.get("target_reputation", 150)
        current = min(done * per_run, target)
        label = self.cfg.get("progress_label", self.task_name)
        # 更新共享状态中本任务对应行
        state = getattr(self, "_progress_state", None)
        if state is not None:
            state[label] = f"{label}：{current}/{target}"
            self._progress_lines(list(state.values()))
        else:
            self._progress_lines([f"{label}：{current}/{target}"])

    def _build_atomic_cfg(self) -> dict:
        """根据任务级配置覆盖 points 到原子任务配置。"""
        import copy as _copy

        effective = _copy.deepcopy(self.atomic_cfg)
        points = self.cfg.get("points")
        if points:
            effective["points"] = _copy.deepcopy(points)
        return effective

    def _run_one_atomic(self, walk_time=None, monitor=None) -> bool:
        """执行一次原子任务，返回是否成功。"""
        task = self.atomic_task_cls(
            self.dm,
            self.war3,
            self.ui,
            self.combat,
            self._build_atomic_cfg(),
            walk_time=walk_time,
            monitor=monitor,
            nearby_cleaner=self.nearby_cleaner,
            state=self._atomic_state,
            navigator=self.navigator,
        )
        try:
            return task.run(stop_event=self._stop_event)
        except _ATOMIC_RETRYABLE_EXC as e:
            logger.error(f"{self.atomic_name}任务异常：{e}")
            return False


class MultiAtomicLoopTask(AtomicLoopTask):
    """多原子任务循环编排 — 同步状态 → 按需接取 → 组合路线 → 提交验证。

    每轮严格按原子任务规则执行：
    1. 先用 -rw 同步各任务进行中/已完成未提交状态；已接取任务继续完成，不放弃重接；
    2. 接取前检查任务执行间隔，间隔从路线第一个杀怪点开始计时；
    3. 新接取后必须用 -rw 按任务名确认；
    4. 交任务后必须用 -rw 按任务名确认；任务行消失才计数，未消失则等待间隔后继续。
    """

    def __init__(self, cfg: dict):
        super().__init__(cfg)
        # key -> AtomicTaskState，跨轮次保持接取/提交/间隔状态
        self._states: dict[str, AtomicTaskState] = {}

    def _state(self, key: str) -> AtomicTaskState:
        """获取或创建某个原子任务的跨轮次状态。"""
        return self._states.setdefault(key, AtomicTaskState())

    def _selected_variant(self) -> dict:
        """返回城市声望当前选中的任务方案；未使用 variants 结构时返回空表。"""
        variants = self.cfg.get("variants")
        if not isinstance(variants, list) or not variants:
            return {}
        selected = self.cfg.get("selected")
        for variant in variants:
            if isinstance(variant, dict) and variant.get("key") == selected:
                return variant
        return variants[0] if isinstance(variants[0], dict) else {}

    def _orchestration_source(self) -> dict:
        """返回本轮多原子编排配置（atomic_tasks + route_segments）。

        兼容三种配置形态：
        1. 个人成就：orchestration.atomic_tasks / orchestration.route_segments；
        2. 城市声望 variants：城市节点 selected 选择一个方案；
        3. 旧版城市声望：城市节点直接写 atomic_task/route，运行时合成单任务编排。
        """
        legacy_key = self.cfg.get("atomic_task")
        if isinstance(legacy_key, str) and legacy_key:
            route_id = self.cfg.get("route", "")
            return {
                "atomic_tasks": [{"key": legacy_key, "walk_time": self.cfg.get("walk_time", 5)}],
                "route_segments": [
                    {
                        "route": route_id,
                        "tasks": [legacy_key],
                        "points": copy.deepcopy(self.cfg.get("points") or []),
                    }
                ],
            }
        variant = self._selected_variant()
        if variant:
            return variant
        orchestration = self.cfg.get("orchestration", {})
        return orchestration if isinstance(orchestration, dict) else {}

    def _atomic_specs(self) -> list:
        """当前编排实际启用的原子任务列表。"""
        specs = self._orchestration_source().get("atomic_tasks") or []
        return specs if isinstance(specs, list) else []

    def _route_segments(self) -> list:
        """当前编排实际启用的路线片段列表。"""
        segments = self._orchestration_source().get("route_segments") or []
        return segments if isinstance(segments, list) else []

    def _popup_inspector(self) -> TaskPopupInspector:
        """创建本轮 -rw 弹窗查询器。"""
        return TaskPopupInspector(self.dm, self.war3, self.full_cfg, self.war3_cfg, self._stop_event)

    def run(self, stop_event=None, progress_callback=None, progress_lines_callback=None):
        """主流程：计算轮数 → 绑定窗口 → 循环（接取 → 组合路线 → 提交验证）。"""
        self._stop_event = stop_event
        self._progress_callback = progress_callback or (lambda text: None)
        self._progress_lines = progress_lines_callback
        times = self._effective_times()
        specs = self._atomic_specs()
        n = len(specs)
        if n == 0:
            logger.error(f"{self.task_name}：未配置 atomic_tasks")
            return

        loop_interval = self.cfg.get("loop", {}).get("interval", 1.5)
        logger.info(self._target_log_message(times, n))
        self._report_progress(0, times)

        hwnd = self.war3.prepare_game_window()
        if not hwnd:
            logger.error("未找到 war3 窗口")
            return

        with self.dm.bind_window(hwnd, bind_cfg=resolve_bind_cfg(self.war3_cfg)):
            get_inference_client(load_chest=False, load_combat=False)
            monitor = self._make_monitor(hwnd)
            try:
                done = self._run_multi_loop(loop_interval, times, monitor, hwnd)
            finally:
                if monitor is not None:
                    monitor.stop()

        logger.info(self._completion_log_message(times, done))

    def _target_log_message(self, times: int, atomic_count: int) -> str:
        """目标日志文案；声望任务按声望点数解释 target。"""
        return f"{self.task_name}目标次数：{times}，每轮最多 {atomic_count} 个任务"

    def _completion_log_message(self, times: int, done: int) -> str:
        """结束日志文案；声望任务按声望点数解释 done。"""
        return f"{self.task_name}结束：目标 {times} 次，成功 {done} 次"

    def _submission_progress(self, submitted_keys: list[str]) -> int:
        """一次提交阶段产生的进度单位；普通多原子任务按提交任务数计。"""
        return len(submitted_keys)

    def _loop_progress_text(self, done: int, times: int) -> str:
        """每轮日志中的进度文案；声望子类按声望点数解释。"""
        return f"已完成 {done}/{times} 次"

    def _report_progress(self, done: int, times: int):
        """默认多原子进度：单行成功次数；声望子类可覆写为城市声望进度。"""
        self._progress_callback(f"成功 {done} / {times}")

    def _run_multi_loop(self, loop_interval: float, times: int, monitor, hwnd) -> int:
        """多原子任务主循环，直到成功提交次数达标；失败轮次不计数。"""
        done = 0
        round_index = 0
        while done < times:
            round_index += 1
            logger.info(f"===== 第 {round_index} 轮（{self._loop_progress_text(done, times)}）=====")

            try:
                route_keys, submit_keys = self._accept_all(hwnd)
                if not route_keys and not submit_keys:
                    logger.warning(f"第 {round_index} 轮：无可执行任务（可能都在等待执行间隔）")
                    wait = self._min_interval_wait()
                    if wait > 0:
                        logger.info(f"等待 {wait:.0f}s 后进入下一轮")
                        self._interruptible_sleep(wait)
                    else:
                        self._interruptible_sleep(loop_interval)
                    continue

                if route_keys:
                    self._run_shared_route(route_keys, monitor, hwnd)

                submitted_keys = self._submit_all(submit_keys, hwnd)
                done += self._submission_progress(submitted_keys)
            except StopTaskError:
                if monitor is not None and monitor.error is not None:
                    raise monitor.error
                logger.info("用户请求停止，终止循环")
                break

            if done > 0:
                self._report_progress(done, times)

            if done < times:
                interval_wait = self._min_interval_wait()
                wait = max(interval_wait, loop_interval)
                if wait > loop_interval:
                    logger.info(f"轮间等待 {wait:.0f}s")
                self._interruptible_sleep(wait)

        return done

    # ── 状态与执行间隔 ────────────────────────────────────

    def _atomic_cfg(self, key: str) -> dict:
        return self._get_nested(getattr(self, "full_cfg", {}), ("war3", "jiubing2", "tasks", "atomic", key))

    def _task_label(self, key: str) -> str:
        task_cls = ATOMIC_TASK_REGISTRY.get(key)
        return task_cls._task_label if task_cls is not None else key

    def _sync_states_from_popup(self, inspector: TaskPopupInspector, hwnd) -> list[str] | None:
        """开轮先用 -rw 同步任务状态；查询失败返回 None，不改动既有状态。"""
        lines = inspector.query_lines(hwnd)
        if lines is None:
            return None
        for spec in self._atomic_specs():
            key = spec.get("key")
            if not key:
                continue
            state = self._state(key)
            status = inspector.status_for(lines, self._task_label(key))
            if status == "absent":
                state.mark_submitted()
            else:
                state.mark_unsubmitted(objective_complete=(status == "complete"))
        return lines

    def _is_task_interval_ready(self, key: str, atomic_cfg: dict, task_cls=None) -> bool:
        """判断任务执行间隔是否已到；首次执行必定可执行。"""
        state = self._state(key)
        if state.objective_complete:
            return True
        respawn = _atomic_respawn_seconds(self.full_cfg, atomic_cfg)
        if respawn <= 0 or state.interval_start_at is None:
            return True
        elapsed = time.time() - state.interval_start_at
        if elapsed < respawn:
            label = task_cls._task_label if task_cls else key
            logger.info(f"跳过 {label}：任务执行间隔还剩 {respawn - elapsed:.0f}s")
            return False
        return True

    def _min_interval_wait(self) -> float:
        """计算最短需要等待的执行间隔（秒），0 表示已有任务可执行或可补提交。"""
        min_wait = float("inf")
        for spec in self._atomic_specs():
            key = spec.get("key")
            if not key:
                continue
            state = self._state(key)
            if state.objective_complete:
                return 0.0
            atomic_cfg = self._atomic_cfg(key)
            respawn = _atomic_respawn_seconds(self.full_cfg, atomic_cfg)
            if respawn <= 0 or state.interval_start_at is None:
                return 0.0
            remaining = respawn - (time.time() - state.interval_start_at)
            if remaining <= 0:
                return 0.0
            min_wait = min(min_wait, remaining)
        return 0.0 if min_wait == float("inf") else min_wait

    # ── 接取阶段 ──────────────────────────────────────────

    def _accept_all(self, hwnd) -> tuple[list[str], list[str]]:
        """同步状态并按需接取，返回 (需走杀怪路线的key, 需提交验证的key)。"""
        specs = self._atomic_specs()
        inspector = self._popup_inspector()
        initial_lines = self._sync_states_from_popup(inspector, hwnd)
        if initial_lines is None:
            logger.warning("开轮 -rw 状态同步失败；已有状态继续执行，新任务本轮不接取")

        route_keys: list[str] = []
        submit_keys: list[str] = []
        candidates: list[tuple[str, object]] = []
        npc_groups: dict[str, list] = {}
        npc_order: list[str] = []

        for spec in specs:
            key = spec.get("key")
            if not key:
                continue
            walk_time = spec.get("walk_time", 5)
            task_cls = ATOMIC_TASK_REGISTRY.get(key)
            if task_cls is None:
                logger.error(f"未注册的原子任务：{key}")
                continue

            state = self._state(key)
            atomic_cfg = self._atomic_cfg(key)

            # 目标已完成但提交未确认：不重走杀怪路线，只补提交
            if state.objective_complete:
                submit_keys.append(key)
                continue

            # 前置任务检查只约束新接取；已进行中的遗留任务仍继续完成
            prereq = getattr(task_cls, "prerequisite_done", None)
            if not state.in_progress and prereq is not None and not prereq:
                logger.warning(f"跳过 {task_cls._task_label}：前置任务未完成")
                continue

            # 进行中和待新接取的任务都必须等执行间隔，避免怪物未刷新
            if not self._is_task_interval_ready(key, atomic_cfg, task_cls):
                continue

            # 已接取未完成的任务继续执行路线，不重复接取、不放弃重接
            if state.in_progress:
                route_keys.append(key)
                submit_keys.append(key)
                continue

            # 开轮弹窗同步失败时，不能可靠排除“同一任务正在进行”，本轮不新接取
            if initial_lines is None:
                continue

            task = task_cls(
                self.dm,
                self.war3,
                self.ui,
                self.combat,
                atomic_cfg,
                walk_time=walk_time,
                nearby_cleaner=self.nearby_cleaner,
                state=state,
                navigator=self.navigator,
            )
            candidates.append((key, task))
            npc_key = task._npc_key
            if npc_key not in npc_groups:
                npc_groups[npc_key] = []
                npc_order.append(npc_key)
            npc_groups[npc_key].append((task, walk_time))

        # 按NPC分组接取：每组走到NPC一次 → 点击NPC → 依次点技能格
        for npc_key in npc_order:
            group = npc_groups[npc_key]
            labels = ", ".join(t._task_label for t, _ in group)
            logger.info(f"接取NPC {npc_key} 的任务：{labels}")
            self._accept_group(group)

        # 接取后必须用 -rw 按任务名验证；验证失败的新任务本轮不执行
        if candidates:
            lines = inspector.query_lines(hwnd)
            if lines is None:
                logger.warning("接取后 -rw 查询失败，新接取任务本轮不执行")
                return route_keys, submit_keys
            for key, task in candidates:
                state = self._state(key)
                status = inspector.status_for(lines, task._task_label)
                if status == "absent":
                    logger.warning(f"{task._task_label}接取后未在 -rw 弹窗出现，判定接取失败")
                    continue
                state.mark_accepted(objective_complete=(status == "complete"))
                progress = inspector.progress_for(lines, task._task_label)
                progress_text = f"，进度 {progress[0]}/{progress[1]}" if progress else ""
                logger.info(f"{task._task_label}接取成功（-rw 状态 {status}{progress_text}）")
                if status == "complete":
                    submit_keys.append(key)
                else:
                    route_keys.append(key)
                    submit_keys.append(key)

        return route_keys, submit_keys

    def _accept_group(self, group: list):
        """走到 NPC 一次 → 点击 NPC 打开对话 → 依次点技能格接取多个任务。"""
        gt = self.war3_cfg["general_time"]
        first_task = group[0][0]
        npc = first_task._npc
        coords = npc["coords"]
        offset = npc.get("walk_offset", [0, 0])
        walk_time = group[0][1]

        self.dm.key_press_char("F1")
        time.sleep(gt)
        self.war3.move_to_minimap_point(
            npc["mini_coords"],
            [coords[0] + offset[0], coords[1] + offset[1]],
            mode=first_task.cfg.get("approach", {}).get("walk_mode", 1),
            wait_time=walk_time,
            stop_event=self._stop_event,
        )

        self.dm.move_to(*coords)
        time.sleep(gt)
        self.dm.left_click()
        time.sleep(self.war3_cfg["small_window_response_time"])

        for task, _ in group:
            entry = (npc.get("skills") or {}).get(task._skill_key) or {}
            grid = entry.get("grid", [1, 1])
            sx, sy = self.ui.get_skill_coords(grid[0], grid[1])
            self.dm.move_to(sx, sy)
            time.sleep(gt)
            self.dm.left_click()
            time.sleep(gt)

    # ── 组合路线阶段 ──────────────────────────────────────

    @staticmethod
    def _single_route_key(route_keys: list):
        """本轮杀怪路线只对应一个原子任务时返回其 key；否则返回 None。"""
        keys = list(dict.fromkeys(route_keys))
        return keys[0] if len(keys) == 1 else None

    def _completion_watch_for_single_route_task(self, route_keys: list, monitor):
        """只有一个活跃原子任务时注册完成提示监测；多任务共享路线无法归属通用提示，保持保守 hard wait。"""
        if monitor is None or self._single_route_key(route_keys) is None:
            return None
        complete_text = (
            self.full_cfg.get("war3", {}).get("jiubing2", {}).get("atomic_task", {}).get("complete_text", "")
        )
        if not complete_text:
            return None
        return monitor.watch(complete_text)

    def _run_shared_route(self, route_keys: list, monitor, hwnd):
        """按本轮需执行任务动态组合原子路线。"""
        route_segments = self._route_segments()
        if not route_segments:
            logger.error(f"{self.task_name}：未配置 route_segments，无法按配置组合杀怪路线")
            return
        points = compose_atomic_route_points(route_segments, route_keys)
        if not points:
            logger.error("本轮任务无可组合路线，无法执行杀怪路线")
            return

        single_key = self._single_route_key(route_keys)
        return_mode = self._atomic_cfg(single_key).get("return_mode") if single_key else None
        final_is_npc_return = single_key is not None and return_mode != "navigate"
        complete_event = self._completion_watch_for_single_route_task(route_keys, monitor)
        combined_event = _AnyEvent(complete_event, self._stop_event) if complete_event is not None else self._stop_event
        gt = self.war3_cfg["general_time"]
        final_return_executed = False
        last_index = len(points) - 1
        try:
            for index, pt in enumerate(points):
                if complete_event is not None and complete_event.is_set():
                    logger.info("检测到任务完成提示，中断剩余杀怪路线，进入提交阶段")
                    break
                if self.nearby_cleaner is not None:
                    self.nearby_cleaner.tick()

                logger.info(f"走到：{pt['desc']}，预计 {pt['time']}s")
                self.dm.key_press_char("F1")
                time.sleep(gt)
                interval_start = pt.get("interval_start") or []
                # 同场景路线的末点是回 NPC 提交走段，不用完成事件中断；
                # 否则完成提示在回程中出现时会打断回程，反而到不了 NPC。
                point_stop_event = self._stop_event if final_is_npc_return and index == last_index else combined_event
                try:
                    self.war3.move_to_minimap_point(
                        pt["mini_coords"],
                        pt["coords"],
                        mode=pt.get("walk_mode", 1),
                        wait_time=pt.get("time", 5),
                        stop_event=point_stop_event,
                    )
                except StopTaskError:
                    if self._stop_event is not None and self._stop_event.is_set():
                        raise
                    if complete_event is None or not complete_event.is_set():
                        raise
                    if interval_start:
                        now = time.time()
                        for key in interval_start:
                            self._state(key).interval_start_at = now
                    logger.info("检测到任务完成提示，提前结束杀怪点等待")
                    break
                if final_is_npc_return and index == last_index:
                    final_return_executed = True
                if interval_start:
                    # 点位 hard wait 完成后才记录；该时间是真实击杀完成时间的保守上界。
                    now = time.time()
                    for key in interval_start:
                        self._state(key).interval_start_at = now

            # 完成提示只用于提前结束杀怪等待；英雄此时通常还在杀怪点，
            # 必须先按任务回程语义到 NPC 附近，后续提交阶段的短 walk_time 只是到位微调。
            if complete_event is not None and complete_event.is_set():
                if return_mode == "navigate":
                    self._navigate_back_to_npc_for_task(single_key)
                elif final_is_npc_return and not final_return_executed:
                    self._walk_final_return_point(points[-1])
        finally:
            if complete_event is not None:
                monitor.unwatch(complete_event)

    def _walk_final_return_point(self, pt: dict):
        """完成事件提前中断杀怪后，按路线末点完整走回 NPC 附近。"""
        logger.info(f"任务完成，按路线末点返回 NPC 附近提交：{pt.get('desc')}")
        self.dm.key_press_char("F1")
        time.sleep(self.war3_cfg["general_time"])
        self.war3.move_to_minimap_point(
            pt["mini_coords"],
            pt["coords"],
            mode=pt.get("walk_mode", 1),
            wait_time=pt.get("time", 5),
            stop_event=self._stop_event,
        )

    def _navigate_back_to_npc_for_task(self, key: str):
        """完成事件提前中断跨层杀怪后，用导航器回任务 NPC。"""
        task_cls = ATOMIC_TASK_REGISTRY.get(key)
        if task_cls is None:
            raise RuntimeError(f"未注册的原子任务：{key}")
        spec = next((item for item in self._atomic_specs() if item.get("key") == key), {})
        task = task_cls(
            self.dm,
            self.war3,
            self.ui,
            self.combat,
            self._atomic_cfg(key),
            walk_time=spec.get("walk_time", 5),
            nearby_cleaner=None,
            state=self._state(key),
            navigator=self.navigator,
        )
        task._stop_event = self._stop_event
        task._navigate_back_to_npc()

    # ── 提交阶段 ──────────────────────────────────────────

    def _submit_all(self, submit_keys: list, hwnd) -> list[str]:
        """走到 NPC 附近自动提交，并用 -rw 按任务名验证，返回成功提交的任务 key。"""
        if not submit_keys:
            return []

        specs = self._atomic_specs()
        npc_groups: dict[str, tuple] = {}
        npc_order: list[str] = []
        for spec in specs:
            key = spec.get("key")
            if key not in submit_keys:
                continue
            walk_time = spec.get("walk_time", 5)
            task_cls = ATOMIC_TASK_REGISTRY.get(key)
            if task_cls is None:
                continue
            atomic_cfg = self._atomic_cfg(key)
            task = task_cls(
                self.dm,
                self.war3,
                self.ui,
                self.combat,
                atomic_cfg,
                walk_time=walk_time,
                nearby_cleaner=None,
                state=self._state(key),
                navigator=self.navigator,
            )
            task._stop_event = self._stop_event
            npc_key = task._npc_key
            if npc_key not in npc_groups:
                npc_groups[npc_key] = (task, walk_time)
                npc_order.append(npc_key)

        for npc_key in npc_order:
            task, walk_time = npc_groups[npc_key]
            self._walk_to_npc(task, walk_time)
            time.sleep(self.war3_cfg.get("general_time", 0.5))

        inspector = self._popup_inspector()
        lines = inspector.query_lines(hwnd)
        if lines is None:
            logger.warning("提交后 -rw 查询失败，本轮提交数按 0 处理")
            return []

        submitted = []
        for key in dict.fromkeys(submit_keys):
            state = self._state(key)
            label = self._task_label(key)
            status = inspector.status_for(lines, label)
            if status == "absent":
                state.mark_submitted()
                submitted.append(key)
                logger.info(f"{label}提交完成（-rw 已消失）")
                if key == "venomous_snake":
                    from GameBot.runner.tasks.war3.jiubing2.atomic.little_flame_snake import LittleFlameSnakeTask

                    LittleFlameSnakeTask.prerequisite_done = True
            else:
                state.mark_unsubmitted(objective_complete=(status == "complete"))
                progress = inspector.progress_for(lines, label)
                progress_text = f"，进度 {progress[0]}/{progress[1]}" if progress else ""
                logger.warning(f"{label}提交后仍在 -rw 弹窗中（状态 {status}{progress_text}），本次不计成功")

        logger.info(f"本轮完成 {len(submitted)} 个任务")
        return submitted

    def _walk_to_npc(self, atomic_task, walk_time: float):
        """走到原子任务的 NPC 附近（用于提交）；跨层任务按导航图回程。"""
        if atomic_task.cfg.get("return_mode") == "navigate":
            atomic_task._walk_to_npc()
            return
        npc = atomic_task._npc
        coords = npc["coords"]
        offset = npc.get("walk_offset", [0, 0])
        self.dm.key_press_char("F1")
        time.sleep(self.war3_cfg["general_time"])
        self.war3.move_to_minimap_point(
            npc["mini_coords"],
            [coords[0] + offset[0], coords[1] + offset[1]],
            mode=atomic_task.cfg.get("approach", {}).get("walk_mode", 1),
            wait_time=walk_time,
            stop_event=self._stop_event,
        )

    # ── 弹窗查询兼容接口 ───────────────────────────────────

    def _check_popup(self, hwnd) -> int:
        """查询 -rw 弹窗任务行数；OCR/弹窗失败返回 -1。"""
        lines = self._popup_inspector().query_lines(hwnd)
        return -1 if lines is None else len(lines)

    def _close_popup(self, close_coords: tuple = None):
        """兼容接口：关闭任务弹窗，实现集中在 TaskPopupInspector。"""
        inspector = TaskPopupInspector(
            self.dm,
            getattr(self, "war3", None),
            getattr(self, "full_cfg", {}),
            self.war3_cfg,
            getattr(self, "_stop_event", None),
        )
        inspector.close_popup(close_coords)

    def _popup_state(self, hwnd, ocr_cfg: dict, area_coords: list, window_kw: str, close_kw: str) -> tuple:
        """兼容接口：检测任务弹窗状态，实现集中在 TaskPopupInspector。"""
        return self._popup_inspector().popup_state(hwnd, ocr_cfg, area_coords, window_kw, close_kw)

    def _wait_text_fade(self, monitor, text: str, max_wait: float = 6.0):
        """等待屏幕提示文本消失，避免重复触发监测。"""
        norm = self.war3._normalize_ocr(text)
        start = time.time()
        while time.time() - start < max_wait:
            if norm not in monitor.latest:
                return
            time.sleep(0.5)


class MultiReputationTask(MultiAtomicLoopTask):
    """多原子声望循环 — 按实际提交的原子任务声望收益加权累计。"""

    @staticmethod
    def _valid_reputation(value) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0

    @staticmethod
    def _format_reputation(value) -> str:
        """声望显示：整数值不保留小数点。"""
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value)

    def _reputation_value(self, key: str, default):
        """读取城市/方案级声望参数；允许选中方案覆盖城市级缺省值。"""
        variant = self._selected_variant()
        return variant.get(key, self.cfg.get(key, default))

    def _atomic_reputation(self, key: str):
        """读取某个原子任务每次提交获得的声望。

        优先级：编排 atomic_tasks 单项覆盖 > 原子任务配置 > 选中方案/城市默认值。
        声望收益本质属于原子任务；城市级 reputation_per_run 只作为旧方案/用户补丁
        可继续使用的缺省值。
        """
        for spec in self._atomic_specs():
            if spec.get("key") == key and self._valid_reputation(spec.get("reputation_per_run")):
                return spec["reputation_per_run"]
        atomic_value = self._atomic_cfg(key).get("reputation_per_run")
        if self._valid_reputation(atomic_value):
            return atomic_value
        return self._reputation_value("reputation_per_run", 5)

    def _reward_summary(self) -> str:
        """当前方案各原子任务声望收益摘要。"""
        parts = []
        for spec in self._atomic_specs():
            key = spec.get("key")
            if key:
                parts.append(f"{self._task_label(key)} +{self._format_reputation(self._atomic_reputation(key))}")
        return "、".join(parts) or "未配置"

    def _effective_times(self) -> int:
        """返回目标声望点数（沿用父类 target/times 主循环接口）。

        多原子组合任务可能在一轮提交多个收益不同的任务，不能用“次数 × 单一收益”
        表达；父类循环中的 done 在声望任务里表示已累计声望点数。
        """
        target = self._reputation_value("target_reputation", 150)
        label = self._selected_variant().get("label", self.atomic_name)
        logger.info(f"每日声望上限 {target}，{label}收益：{self._reward_summary()}，按实际提交加权累计")
        return target

    def _submission_progress(self, submitted_keys: list[str]) -> int:
        """按实际提交的原子任务加权累计声望。"""
        return sum(self._atomic_reputation(key) for key in submitted_keys)

    def _loop_progress_text(self, done: int, times: int) -> str:
        return f"已累积声望 {self._format_reputation(done)}/{times}"

    def _target_log_message(self, times: int, atomic_count: int) -> str:
        return f"{self.task_name}目标声望：{times}，每轮最多 {atomic_count} 个任务"

    def _completion_log_message(self, times: int, done: int) -> str:
        return f"{self.task_name}结束：目标声望 {times}，累计 {self._format_reputation(min(done, times))}/{times}"

    def _report_progress(self, done: int, times: int):
        """报告声望进度到浮窗：只更新本城市对应行，保留其他城市行不变。"""
        if self._progress_lines is None:
            return
        target = self._reputation_value("target_reputation", 150)
        current = min(done, target)
        label = self.cfg.get("progress_label", self.task_name)
        current_text = self._format_reputation(current)
        state = getattr(self, "_progress_state", None)
        if state is not None:
            state[label] = f"{label}：{current_text}/{target}"
            self._progress_lines(list(state.values()))
        else:
            self._progress_lines([f"{label}：{current_text}/{target}"])
