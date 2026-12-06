"""
钓鱼任务
"""

import sys
import time
from typing import TYPE_CHECKING, Optional

from GameBot.config import config, get_task_view, resolve_bind_cfg
from GameBot.runner.business.war3 import War3Business
from GameBot.runner.business.war3.jiubing2 import ItemTable, NearbyCleaner, get_inventory_hotkey
from GameBot.runner.driver import create_dm_client
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import StopTaskError, logger, setup_global_exception_hook, setup_log_file
from GameBot.utils.logger import log_dir

if TYPE_CHECKING:
    from GameBot.runner.driver.base import DmClientBase


class FishingTask:
    __doc__ = "钓鱼业务"

    def __init__(
        self,
        cfg: dict,
        task_name: str = "war3.jiubing2.tasks.others.fishing",
        stop_event=None,
        progress_callback=None,
        dm: Optional["DmClientBase"] = None,
    ):
        self.task_cfg = cfg
        self.dm: "DmClientBase" = dm or create_dm_client()
        self._stop_event = stop_event
        self._progress_callback = progress_callback or (lambda text: None)
        self.war3_cfg = cfg.get("war3", {})
        self.war3 = War3Business(self.dm, self.war3_cfg)
        # 任务视图：沿 extends 链深合并（fishing → 变体），变体不写的参数自动从基任务继承
        # target_player 在变体 [this] 里配置，注入 war3 做多开窗口认领
        self.fishing_cfg = get_task_view(cfg, task_name)
        self.war3.target_player = self.fishing_cfg.get("target_player", "")
        self.war3.task_name = task_name
        self.check_cfg = self.fishing_cfg.get("check", {})
        self.prompt_cfg = cfg.get("war3", {}).get("jiubing2", {}).get("prompt_text", {})
        self.hero_cfg = cfg.get("hero", {})
        rod = ItemTable.from_cfg(cfg).item("fishing_rod")
        self.fishing_hotkey = get_inventory_hotkey(self.hero_cfg, rod.id)
        self._rod_cd = rod.cd  # 鱼竿冷却（秒），物品表 war3.jiubing2.items[fishing_rod]
        self._next_cast_at = 0.0
        self._last_success_text = ""
        self._ocr_bbox = self.prompt_cfg.get("last_area_coords")
        self._success_count = 0
        self._hook_no_success_count = 0
        clear_nearby_probability = self.fishing_cfg.get("clear_nearby_probability", 0)
        self.nearby_cleaner = (
            NearbyCleaner(
                self.war3,
                cfg.get("war3", {}).get("jiubing2", {}).get("command", {}),
                probability=clear_nearby_probability,
            )
            if clear_nearby_probability > 0
            else None
        )

    def _interruptible_wait(self, seconds: float):
        """可被停止信号中断的等待，检测到停止时抛出 StopTaskError。"""
        if self._stop_event is not None:
            if self._stop_event.wait(seconds):
                raise StopTaskError("用户请求停止任务")
        else:
            time.sleep(seconds)

    def test_check_area(self, duration=5):
        """抛竿后测试中钩检测区域：报红像素计数 + 框选区域。"""
        logger.info("测试模式：先抛竿再检测中钩区域")
        self._cast_rod()
        self._interruptible_wait(1)
        x1, y1, x2, y2 = self.check_cfg["status_area_coords"]
        color_str = f"{self.check_cfg.get('hook_color', 'ff0000')}-{self.check_cfg.get('hook_delta_color', '000000')}"
        cnt = self.dm.count_color(x1, y1, x2, y2, color_str)
        logger.info(
            f"抛竿后红像素计数={cnt}（阈值 {self.check_cfg.get('hook_count_jump', 40)}），颜色={color_str}, 区域=[{x1},{y1},{x2},{y2}]"
        )
        self.dm.move_to(x1, y1)
        self._interruptible_wait(0.1)
        self.dm.left_down()
        self._interruptible_wait(0.1)
        self.dm.move_to(x2, y2)
        logger.info(f"框选检测区域 [{x1},{y1},{x2},{y2}]，{duration}s 后继续")
        self._interruptible_wait(duration)
        self.dm.left_up()

    def _cast_rod(self):
        # 双击 F1 以英雄为中心重置游戏窗口视角
        logger.info(f"抛竿：F1×2 → 移动到 {self.fishing_cfg['hook_coords']} → 按键 {self.fishing_hotkey} → 左键点击")
        self.dm.key_press_char("f1")
        self._interruptible_wait(0.05)
        self.dm.key_press_char("f1")
        self._interruptible_wait(0.1)
        # 鼠标移动到鱼钩位置，使用快捷键钓鱼
        (self.dm.move_to)(*self.fishing_cfg["hook_coords"])
        self._interruptible_wait(0.1)
        self.dm.key_press_char(self.fishing_hotkey)
        self._interruptible_wait(0.1)
        self.dm.left_click()
        self._next_cast_at = time.perf_counter() + self._rod_cd  # 点击生效，鱼竿进入冷却
        self._interruptible_wait(0.05)

    def _wait_and_retract(self) -> bool:
        """等待中钩并收竿，返回是否已按下收竿键。

        红像素突增（三角形翻格 0→113/139）标记一次红出现；首次突增仅作锚点
        不按，红出现周期写死 red_period（实测 ~3s），锚点+period 时刻收竿
        （注入延迟让落点自然进入红窗口）。锚定后不再响应红像素变化。
        """
        timeout = self.check_cfg.get("hook_timeout", 15)
        interval = self.check_cfg.get("hook_check_interval", 0.005)
        jump = self.check_cfg.get("hook_count_jump", 40)
        period = self.check_cfg.get("red_period", 3.0)
        x1, y1, x2, y2 = self.check_cfg["status_area_coords"]
        color_str = f"{self.check_cfg.get('hook_color', 'ff0000')}-{self.check_cfg.get('hook_delta_color', '000000')}"
        start = time.perf_counter()
        prev = None
        t_red = None
        checks = 0
        while time.perf_counter() - start < timeout:
            if self._stop_event is not None and self._stop_event.is_set():
                logger.debug(f"等待中钩被停止打断：{checks} 次检测，末次红像素 {prev}")
                self._dump_check_region("stop")
                return False
            cur = self.dm.count_color(x1, y1, x2, y2, color_str)
            checks += 1
            now = time.perf_counter()
            if t_red is None and prev is not None and cur - prev >= jump:
                t_red = now  # 锚点：首次红出现不按，锚点+period 收竿
                logger.debug(f"红出现锚点：突增 {prev}→{cur}，t={now - start:.2f}s")
            prev = cur
            # 锚定后到达周期目标时刻 → 收竿
            if t_red is not None and now >= t_red + period:
                self.dm.key_press_char("s")
                logger.debug(f"预判收竿：锚点后 {period * 1000:.0f}ms")
                return True
            time.sleep(interval)

        logger.warning(f"等待中钩超时（{timeout}s）— 请检查检测区域坐标（{checks} 次检测，末次红像素 {prev}）")
        self._dump_check_region("timeout")
        return False

    def _dump_check_region(self, tag: str):
        """诊断：把当前检测区域帧落盘，核对帧内红是否常驻/与肉眼所见一致。"""
        x1, y1, x2, y2 = self.check_cfg["status_area_coords"]
        path = log_dir / f"fishing_check_{tag}_{int(time.time())}.png"
        try:
            self.dm.capture_region(x1, y1, x2, y2, str(path))
            logger.debug(f"已保存检测区域截图: {path}")
        except Exception as e:
            logger.debug(f"检测区域截图失败: {e}")

    def run_fishing_loop(self):
        """钓鱼主循环（不绑定窗口，需调用方已绑定）。"""
        logger.info("开始钓鱼")
        if self.fishing_cfg.get("is_test_check", False):
            self.test_check_area()
            return

        loop_cfg = self.fishing_cfg.get("loop", {})
        max_times = loop_cfg.get("count", 10000)
        interval = loop_cfg.get("interval", 1)

        # 预热 WGC：for_hwnd 惰性创建且 start() 同步等首帧（~0.5-1s），
        # 抛竿前先取一帧建好会话，否则填充排的头几秒无帧可检、突增被吞进基线
        self.dm.grab_rgb(*self.check_cfg["status_area_coords"])
        logger.debug("WGC 预热完成")

        for i in range(max_times):
            if self._stop_event is not None and self._stop_event.is_set():
                raise StopTaskError("用户请求停止任务")

            # 等鱼竿冷却（从上次点击生效算起，cd 见物品表 fishing_rod）
            cd_wait = self._next_cast_at - time.perf_counter()
            if cd_wait > 0:
                self._interruptible_wait(cd_wait)

            logger.info(f"抛竿 {i + 1}/{max_times}")
            self._progress_callback(f"抛竿 {i + 1}/{max_times}")
            self._cast_rod()

            hooked = self._wait_and_retract()
            if not hooked:
                self._hook_no_success_count += 1
                logger.warning(f"未检测到中钩，连续 {self._hook_no_success_count} 次未成功")
            else:
                self._hook_no_success_count = 0

            # 清理附近物品
            if self.nearby_cleaner is not None:
                self.nearby_cleaner.tick()

            self._interruptible_wait(interval)

        logger.info(f"钓鱼结束，共抛竿 {max_times} 次")

    def run(self):
        """钓鱼主入口 — 查找窗口、绑定、运行钓鱼循环。"""
        hwnd = self.war3.prepare_game_window()
        if not hwnd:
            logger.error("未找到 war3 窗口")
            return

        with self.dm.bind_window(hwnd, bind_cfg=resolve_bind_cfg(self.war3_cfg)):
            self.run_fishing_loop()


def main():
    setup_global_exception_hook()
    # 第一个命令行参数可指定任务配置名（变体配置，如 fishing_player_a 认领指定玩家窗口）
    # 用法：python -m GameBot.runner.tasks.war3.jiubing2.others.fishing fishing_player_a
    task_name = "war3.jiubing2.tasks.others.fishing"
    if "-h" in sys.argv[1:] or "--help" in sys.argv[1:]:
        print("用法: python -m GameBot.runner.tasks.war3.jiubing2.others.fishing --profile <方案名或id>")
        sys.exit(0)
    from GameBot.config.profiles import entry_profile_setup

    profile, _positional = entry_profile_setup(config, sys.argv[1:], "others.fishing")
    cfg = config.load_task(task_name)
    if profile:
        logger.info(f"按方案启动: {profile['name']}（账号 {profile['account']}）")

    # 显示名动态计算：变体配置带 target_player 时拼上玩家名，如"钓鱼-玩家A"
    target_player = get_task_view(cfg, task_name).get("target_player", "")
    title = f"钓鱼-{target_player}" if target_player else "钓鱼"

    setup_log_file(title)
    logger.info(f"############################# {title} #############################")
    if task_name != "war3.jiubing2.tasks.others.fishing":
        logger.info(f"使用指定配置: {task_name}")

    def task_wrapper(stop_event, progress_callback):
        FishingTask(cfg, task_name=task_name, stop_event=stop_event, progress_callback=progress_callback).run()

    run_with_float_window(
        title, task_wrapper, countdown_seconds=5, float_cfg=(cfg.get("base", {}).get("float_window", {}))
    )


if __name__ == "__main__":
    main()
