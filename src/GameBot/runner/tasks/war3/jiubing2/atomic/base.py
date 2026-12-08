"""
原子任务基类 — 接取任务 → 沿路线清怪 → 检测完成 → 回 NPC 交任务。

子类需指定类属性：
- _task_label：任务显示名（用于日志）
- _walk_offset：走到 NPC 附近的坐标偏移 [dx, dy]
- _skill_key：NPC 技能面板（anchors.<npc>.skills）中本任务条目的键名

子类需实现：
- _npc：返回任务 NPC 配置（含 coords / mini_coords / walk_mode / time 等）
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Optional

from GameBot.runner.tasks.war3.jiubing2.atomic.state import AtomicTaskState, TaskPopupInspector
from GameBot.utils import StopTaskError, logger

if TYPE_CHECKING:
    from GameBot.runner.business.war3 import TextMonitor, War3Business
    from GameBot.runner.business.war3.jiubing2 import CombatHelper, GameUI, NearbyCleaner
    from GameBot.runner.driver.base import DmClientBase as DmClient


class AtomicTaskBase:
    """原子任务基类。

    封装"接取 → 路线清怪 → 检测完成 → 回 NPC 提交"的通用流程。
    子类通过类属性差异化 NPC 定位、行走偏移和技能格选择。
    """

    _task_label = "原子任务"  # 任务显示名（子类覆写）
    _walk_offset = [0, 0]  # 走到 NPC 附近的坐标偏移（子类覆写）
    _skill_key = ""  # NPC 技能面板 skills 表中本任务条目的键名（子类覆写）
    _npc_key = ""  # NPC 唯一标识（场景名+NPC名，子类覆写或自动推断）

    def __init__(
        self,
        dm: "DmClient",
        war3: "War3Business",
        ui: "GameUI",
        combat: "CombatHelper",
        task_cfg: dict,
        walk_time: Optional[float] = None,
        monitor: "TextMonitor" = None,
        nearby_cleaner: "NearbyCleaner" = None,
        state: AtomicTaskState = None,
        navigator=None,
    ):
        self.dm = dm
        self.war3 = war3
        self.ui = ui
        self.combat = combat
        self.cfg = task_cfg
        # 走到任务 NPC 的等待时间覆盖（None 则用 npc 配置的 time）
        self.walk_time = walk_time
        # 持续文字监测器（TextMonitor）；为 None 时回退到 war3 的起停式 watcher/wait_for_text
        self.monitor = monitor
        # 定时清理英雄附近物品（由上层 AtomicLoopTask 传入，在路线点之间调用 tick）
        self.nearby_cleaner = nearby_cleaner
        # 用户停止事件（由 run 参数传入，None 时不支持中断）
        self._stop_event = None
        # 跨轮次保持的任务状态；独立单次运行时由本实例自建
        self.state = state if state is not None else AtomicTaskState()
        # 场景导航器（跨层任务 return_mode=navigate 时用于回程交任务；同区域任务可为 None）
        self.navigator = navigator

    def _interruptible_wait(self, seconds: float):
        """可被停止信号中断的等待，检测到停止时抛出 StopTaskError。"""
        if self._stop_event is not None:
            if self._stop_event.wait(seconds):
                raise StopTaskError("用户请求停止任务")
        else:
            time.sleep(seconds)

    def run(self, stop_event=None) -> bool:
        self._stop_event = stop_event
        logger.info(f"开始{self._task_label}任务")
        hwnd = self.war3._find_war3_hwnd()
        if not hwnd:
            logger.error("未找到 war3 窗口，无法检查任务弹窗")
            return False
        try:
            if not self._accept(hwnd):
                logger.error("接取任务失败或接取状态未通过 -rw 确认")
                return False
            if not self._clear_route():
                logger.error("杀怪阶段失败")
                return False
            if not self._verify_submission(hwnd):
                logger.warning(f"{self._task_label}提交后未确认完成，本次不计成功")
                return False
        except StopTaskError:
            logger.info(f"用户请求停止，终止{self._task_label}任务")
            raise
        logger.info(f"{self._task_label}任务完成")
        return True

    @property
    def _npc(self) -> dict:
        """任务 NPC 配置（子类必须实现）。"""
        raise NotImplementedError

    def _on_point_arrival(self, pt: dict, complete_event) -> None:
        """到达路线点后的钩子（子类可覆写，例如施放技能）。"""
        pass

    # ── 接取任务 ──────────────────────────────────────────

    def _popup_inspector(self) -> TaskPopupInspector:
        """创建本轮 -rw 弹窗查询器。"""
        return TaskPopupInspector(self.dm, self.war3, self.combat.cfg, self.combat.war3_cfg, self._stop_event)

    def _accept(self, hwnd) -> bool:
        """确保任务已接取；已接取任务继续完成，不放弃重接。"""
        inspector = self._popup_inspector()
        if self.state.in_progress:
            logger.info(f"{self._task_label}仍在进行中，继续完成，不重复接取")
            return True

        # 接取前必须用 -rw 排除同一任务正在进行；查询失败时不能安全接取
        before_lines = inspector.query_lines(hwnd)
        if before_lines is None:
            logger.warning(f"{self._task_label}接取前 -rw 查询失败，取消本次接取")
            return False
        before_status = inspector.status_for(before_lines, self._task_label)
        if before_status != "absent":
            self.state.mark_accepted(objective_complete=(before_status == "complete"))
            logger.info(f"{self._task_label}已在 -rw 弹窗中，继续完成，不重复接取")
            return True

        self._click_accept()
        lines = inspector.query_lines(hwnd)
        if lines is None:
            logger.warning(f"{self._task_label}接取后 -rw 查询失败")
            return False

        status = inspector.status_for(lines, self._task_label)
        if status == "absent":
            logger.warning(f"{self._task_label}接取后未在 -rw 弹窗出现，判定接取失败")
            return False

        self.state.mark_accepted(objective_complete=(status == "complete"))
        progress = inspector.progress_for(lines, self._task_label)
        progress_text = f"，进度 {progress[0]}/{progress[1]}" if progress else ""
        logger.info(f"{self._task_label}接取成功（-rw 状态 {status}{progress_text}）")
        return True

    def _click_accept(self) -> None:
        """走到 NPC 并点击任务格子；是否接取成功由 -rw 弹窗最终判定。"""
        gt = self.combat.war3_cfg["general_time"]
        npc = self._npc
        self.dm.key_press_char("F1")
        self._interruptible_wait(gt)
        coords = npc["coords"]
        offset = npc.get("walk_offset", [0, 0])
        # 先走到 NPC 附近，再点击接任务（走法/等待是任务自身的接近参数 approach.*）
        approach = self.cfg.get("approach", {})
        wait_time = self.walk_time if self.walk_time is not None else approach.get("walk_time", 5)
        self.war3.move_to_minimap_point(
            npc["mini_coords"],
            [coords[0] + offset[0], coords[1] + offset[1]],
            mode=approach.get("walk_mode", 1),
            wait_time=wait_time,
            stop_event=self._stop_event,
        )
        # 点击任务 NPC
        self.dm.move_to(*coords)
        self._interruptible_wait(gt)
        self.dm.left_click()
        self._interruptible_wait(self.combat.war3_cfg["small_window_response_time"])
        # 点击任务技能格
        entry = (npc.get("skills") or {}).get(self._skill_key) or {}
        grid = entry.get("grid", [1, 1])
        sx, sy = self.ui.get_skill_coords(grid[0], grid[1])
        self.dm.move_to(sx, sy)
        self._interruptible_wait(gt)
        self.dm.left_click()
        self._interruptible_wait(gt)

    # ── 路线清怪 ──────────────────────────────────────────

    def _clear_route(self) -> bool:
        """沿路线点推进，后台 OCR 实时检测"已完成"。

        若上次 -rw 已显示目标完成但提交未确认，本轮只回 NPC 补提交，不重走杀怪路线。

        中途检测到完成时，不再按路线依次走，立刻执行最后一个路线点（回 NPC 附近，
        不中断、走完整等待时间）以自动提交；路线正常走完则最后一点已执行，无需再走。
        """
        if self.state.objective_complete:
            logger.info(f"{self._task_label}目标已完成，直接回 NPC 补提交")
            self._walk_to_npc()
            return True

        complete_text = (
            self.combat.cfg.get("war3", {}).get("jiubing2", {}).get("atomic_task", {}).get("complete_text", "")
        )
        if self.monitor is not None:
            complete_event = self.monitor.watch(complete_text)
        else:
            # 无持续监测器时回退到起停式后台监测线程
            interval = (
                self.combat.cfg.get("war3", {}).get("jiubing2", {}).get("atomic_task", {}).get("monitor_interval", 0.2)
            )
            complete_event = self.war3.start_text_watcher(
                self.combat.cfg.get("war3", {}).get("jiubing2", {}).get("prompt_text"), complete_text, interval=interval
            )
        # 组合事件：complete_event 或用户 stop_event 任一触发即中断行走
        combined_event = _CombinedEvent(complete_event, self._stop_event)
        points = self.cfg.get("points", [])
        gt = self.combat.war3_cfg["general_time"]

        try:
            # 沿路线推进，检测到完成即中断后续路线点
            for pt in points:
                if complete_event.is_set():
                    break
                # 定时清理英雄附近物品（在路线点之间执行）
                if self.nearby_cleaner is not None:
                    self.nearby_cleaner.tick()
                logger.info(f"走到：{pt.get('desc')}，预计 {pt.get('time', 5)}s")
                self.dm.key_press_char("F1")
                self._interruptible_wait(gt)
                try:
                    first_kill = bool(pt.get("first_kill"))
                    self.war3.move_to_minimap_point(
                        pt.get("mini_coords"),
                        pt.get("coords"),
                        mode=pt.get("walk_mode", 1),
                        wait_time=pt.get("time", 5),
                        stop_event=combined_event,
                    )
                    self._on_point_arrival(pt, complete_event)
                    if first_kill:
                        # 点位 hard wait 与动作完成后再记录，作为真实击杀完成时间的保守上界；
                        # 不能用开始前往该点的时间，否则会比真实击杀时间偏早。
                        self.state.interval_start_at = time.time()
                        logger.debug(f"{self._task_label}第一个杀怪点执行完成，记录任务间隔起点")
                except StopTaskError:
                    if self._stop_event is not None and self._stop_event.is_set():
                        raise  # 用户停止，向上传播
                    # 完成事件说明怪物目标已经达成；中断时刻晚于或等于真实击杀完成时间，
                    # 可作为下一轮间隔的保守起点。
                    if pt.get("first_kill"):
                        self.state.interval_start_at = time.time()
                        logger.debug(f"{self._task_label}完成提示中断首杀点，记录保守任务间隔起点")
                    break

            # 屏幕完成提示只用于提前中断路线；未检测到不代表失败。
            # 是否完成必须以回 NPC 后的 -rw 弹窗状态为准，因此仍继续返回 NPC 提交验证。
            if not complete_event.is_set():
                logger.warning("路线走完仍未检测到完成提示，继续回 NPC 用 -rw 验证")

            # 确保回到 NPC 附近以自动提交任务（移动可能被 complete_event 中断，英雄未必已到达）
            if self.cfg.get("return_mode") == "navigate":
                self._navigate_back_to_npc()
            elif points:
                last_pt = points[-1]
                logger.info(f"任务完成，返回NPC附近提交：{last_pt.get('desc')}")
                self.dm.key_press_char("F1")
                self._interruptible_wait(gt)
                self.war3.move_to_minimap_point(
                    last_pt.get("mini_coords"),
                    last_pt.get("coords"),
                    mode=last_pt.get("walk_mode", 1),
                    wait_time=last_pt.get("time", 5),
                    stop_event=self._stop_event,
                )
            return True
        finally:
            if self.monitor is not None:
                self.monitor.unwatch(complete_event)
            else:
                self.war3.stop_text_watcher(complete_event)

    def _navigate_back_to_npc(self) -> None:
        """跨层任务回程：调导航器按导航图回任务 NPC（物品边 + 步行 + 传送自动拼接）。

        导航终点锚点的接近走段已含 walk_offset，到位即在 NPC 附近，可触发自动提交。
        """
        if self.navigator is None:
            raise RuntimeError(f"{self._task_label}声明 return_mode=navigate，但未装配 SceneNavigator")
        dest = self._npc_key
        logger.info(f"{self._task_label}杀怪完成，导航回 NPC 交任务：{dest}")
        self.navigator.travel_to_in_current_binding(
            dest,
            start="ingame.*",
            stop_event=self._stop_event,
            label=f"{self._task_label}回程交任务",
        )

    def _walk_to_npc(self) -> None:
        """走到任务 NPC 附近（用于自动提交）。"""
        if self.cfg.get("return_mode") == "navigate":
            self._navigate_back_to_npc()
            return
        npc = self._npc
        coords = npc["coords"]
        offset = npc.get("walk_offset", [0, 0])
        gt = self.combat.war3_cfg["general_time"]
        self.dm.key_press_char("F1")
        self._interruptible_wait(gt)
        approach = self.cfg.get("approach", {})
        wait_time = self.walk_time if self.walk_time is not None else approach.get("walk_time", 5)
        self.war3.move_to_minimap_point(
            npc["mini_coords"],
            [coords[0] + offset[0], coords[1] + offset[1]],
            mode=approach.get("walk_mode", 1),
            wait_time=wait_time,
            stop_event=self._stop_event,
        )

    def _verify_submission(self, hwnd) -> bool:
        """交任务后用 -rw 验证：任务行消失才算本次成功并计数。"""
        inspector = self._popup_inspector()
        lines = inspector.query_lines(hwnd)
        if lines is None:
            logger.warning(f"{self._task_label}提交后 -rw 查询失败，本次不计成功")
            return False

        status = inspector.status_for(lines, self._task_label)
        if status == "absent":
            self.state.mark_submitted()
            return True

        self.state.mark_unsubmitted(objective_complete=(status == "complete"))
        progress = inspector.progress_for(lines, self._task_label)
        progress_text = f"，进度 {progress[0]}/{progress[1]}" if progress else ""
        logger.warning(f"{self._task_label}提交后仍在 -rw 弹窗中（状态 {status}{progress_text}），本次不计成功")
        return False


class _CombinedEvent:
    """组合两个 threading.Event：任一被 set 即视为触发。

    用于让 move_to_minimap_point 的 stop_event 同时响应任务完成事件和用户停止事件。
    """

    def __init__(self, *events):
        self._events = [e for e in events if e is not None]

    def is_set(self) -> bool:
        return any(e.is_set() for e in self._events)

    def wait(self, timeout: float = None) -> bool:
        """轮询等待，任一事件被 set 即返回 True。

        用短轮询周期（0.1s）模拟多事件 wait，避免依赖底层实现。
        """
        if not self._events:
            if timeout is not None:
                time.sleep(timeout)
            return False
        deadline = None
        if timeout is not None:
            deadline = time.monotonic() + timeout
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
