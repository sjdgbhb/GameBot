"""
城门骚扰原子任务
流程：走到 NPC → 点技能格接任务 → 沿路线 A 过去 → OCR 检测完成 → 回 NPC 交任务。
后台 OCR 线程实时监测任务进度，检测到完成立即中断移动。
"""

from GameBot.config import config, resolve_bind_cfg
from GameBot.inference import get_inference_client
from GameBot.runner import create_dm_client
from GameBot.runner.business.war3 import War3Business
from GameBot.runner.business.war3.jiubing2 import CombatHelper, GameUI
from GameBot.runner.business.war3.jiubing2.entity_registry import scene_anchor_view
from GameBot.runner.tasks.war3.jiubing2.atomic.base import AtomicTaskBase
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import logger, setup_log_file
from GameBot.utils.exception_handler import setup_global_exception_hook


class GateHarassmentTask(AtomicTaskBase):
    """城门骚扰原子任务。"""

    _task_label = "城门骚扰"
    _walk_offset = [-100, 0]
    _task_grid_key = "harassment_grid"

    @property
    def _npc(self) -> dict:
        """任务 NPC（黑石城守卫队长）。"""
        scenes = self.combat.cfg.get("war3", {}).get("jiubing2", {}).get("scenes", {})
        return scene_anchor_view(scenes.get("blackstone_city", {}), "guard_captain")

    def _on_point_arrival(self, pt: dict, complete_event) -> None:
        """到达路线点后执行 actions。"""
        if complete_event.is_set():
            return
        self.combat.execute_actions(pt, pt.get("coords"), stop_event=self._stop_event)


# ── 独立运行入口 ──────────────────────────────────────────


def main():
    setup_global_exception_hook()
    setup_log_file("城门骚扰任务")
    logger.info("############################# 城门骚扰任务 #############################")

    cfg = config.load_task("war3.jiubing2.tasks.atomic.blackstone_gate_harassment")
    task_cfg = cfg["war3"]["jiubing2"]["tasks"]["atomic"]["blackstone_gate_harassment"]

    def task_wrapper(stop_event, progress_callback=None):
        # 创建任务所需对象（所有配置来自单一 load_task 结果）
        dm = create_dm_client()
        war3_cfg = cfg.get("war3", {})
        hero_cfg = cfg.get("hero", {})
        war3 = War3Business(dm, war3_cfg)

        ui = GameUI(dm, war3_cfg, hero_cfg, cfg, war3)
        combat = CombatHelper(dm, war3_cfg, hero_cfg, cfg, war3)

        # 按绑定模式查找 war3 窗口（后台模式不要求前台，前台时会自动切走焦点）
        hwnd = war3.find_game_window()
        if not hwnd:
            logger.error("未找到 war3 窗口")
            return
        # 尺寸调整放在绑定前：dx2 挂钩后 resize 会重建交换链导致闪屏
        war3.set_client_size(hwnd)
        with dm.bind_window(hwnd, bind_cfg=resolve_bind_cfg(war3_cfg)):
            # 预热 OCR 子进程（仅需 OCR，不加载 AI 模型），避免占用 wait_for_text 超时
            get_inference_client(load_chest=False, load_combat=False)
            task = GateHarassmentTask(dm, war3, ui, combat, task_cfg)
            task.run(stop_event=stop_event)

    run_with_float_window(
        "城门骚扰任务", task_wrapper, countdown_seconds=5, float_cfg=cfg.get("base", {}).get("float_window", {})
    )


if __name__ == "__main__":
    main()
