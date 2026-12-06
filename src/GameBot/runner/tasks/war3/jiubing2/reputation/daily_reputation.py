"""
每日声望任务 — 获取黑石城、森之城声望各 150 点。
流程：黑石城声望（城门骚扰 x N）→ 森之城声望（内部自动转场 + 迅猛野兽 x N）。
转场逻辑封装在 ForestReputationTask._travel_to_forest_city。
配置仅通过一次 config.load_task("war3.jiubing2.tasks.reputation.daily_reputation") 加载，
依赖闭包含 tasks.atomic.blackstone_gate_harassment / tasks.atomic.swift_beast /
scenes.menethil / heroes.paladin，并注入到子任务与业务对象。
"""

from GameBot.config import config
from GameBot.runner.tasks.war3.jiubing2.reputation.blackstone_reputation import BlackstoneReputationTask
from GameBot.runner.tasks.war3.jiubing2.reputation.forest_reputation import ForestReputationTask
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import logger, setup_log_file
from GameBot.utils.exception_handler import setup_global_exception_hook


class DailyReputationTask:
    """每日声望 — 顺序编排：黑石城声望 → 森之城声望（内部自动转场）。"""

    def __init__(self, cfg: dict):
        self.cfg = cfg["war3"]["jiubing2"]["tasks"]["reputation"]["daily_reputation"]
        self.blackstone = BlackstoneReputationTask(cfg)
        self.forest = ForestReputationTask(cfg)

    @property
    def task_name(self) -> str:
        return self.cfg.get("name", "每日声望")

    def run(self, stop_event=None, progress_lines_callback=None):
        orchestration = self.cfg.get("orchestration", {})
        enable_blackstone = orchestration.get("blackstone", {}).get("enabled", True)
        enable_forest = orchestration.get("forest", {}).get("enabled", True)
        targets_desc = []
        if enable_blackstone:
            targets_desc.append("黑石城")
        if enable_forest:
            targets_desc.append("森之城")
        logger.info(f"{self.task_name}开始（目标: {' + '.join(targets_desc) or '无'}）")

        # 初始化浮窗显示和共享状态
        progress_state = {}
        if progress_lines_callback is not None:
            lines = []
            if enable_blackstone:
                bs_target = self.blackstone.cfg.get("target_reputation", 150)
                bs_label = self.blackstone.cfg.get("progress_label", "黑石城")
                progress_state[bs_label] = f"{bs_label}：0/{bs_target}"
                lines.append(progress_state[bs_label])
            if enable_forest:
                fs_target = self.forest.cfg.get("target_reputation", 150)
                fs_label = self.forest.cfg.get("progress_label", "森之城")
                progress_state[fs_label] = f"{fs_label}：0/{fs_target}"
                lines.append(progress_state[fs_label])
            progress_lines_callback(lines)

        # 将共享状态传给子任务，使各子任务只更新自己的行
        if enable_blackstone:
            self.blackstone._progress_state = progress_state
        if enable_forest:
            self.forest._progress_state = progress_state

        # 1) 黑石城声望
        if enable_blackstone:
            self.blackstone.run(stop_event=stop_event, progress_lines_callback=progress_lines_callback)

        # 2) 黑石城 → 森之城自动寻路转场，再执行森之城声望
        if enable_forest and (stop_event is None or not stop_event.is_set()):
            self._travel_to_forest(stop_event)
            self.forest.run(stop_event=stop_event, progress_lines_callback=progress_lines_callback, skip_travel=True)

        logger.info(f"{self.task_name}结束")

    def _travel_to_forest(self, stop_event=None):
        """按目的地自动寻路，执行黑石城 → 森之城转场段。

        enabled=false 表示玩家已自行处理好位置，本编排不再自动转场。
        """
        transfer = self.cfg.get("orchestration", {}).get("transfer_to_forest", {})
        if not transfer.get("enabled", True):
            logger.info("黑石城 → 森之城转场段已禁用，跳过自动转场")
            return
        destination = transfer.get("destination")
        if not destination:
            raise RuntimeError("黑石城 → 森之城转场段 enabled=true 但未配置 destination")
        logger.info("黑石城 → 森之城转场")
        self.forest.nav.travel_to(destination, start="ingame.*", stop_event=stop_event, label="黑石城 → 森之城")


def main():
    setup_global_exception_hook()
    setup_log_file("每日声望")
    logger.info("############################# 每日声望 #############################")
    cfg = config.load_task("war3.jiubing2.tasks.reputation.daily_reputation")

    def task_wrapper(stop_event, progress_callback=None, progress_lines_callback=None):
        DailyReputationTask(cfg).run(stop_event=stop_event, progress_lines_callback=progress_lines_callback)

    run_with_float_window(
        "每日声望", task_wrapper, countdown_seconds=5, float_cfg=cfg.get("base", {}).get("float_window", {})
    )


if __name__ == "__main__":
    main()
