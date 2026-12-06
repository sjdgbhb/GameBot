"""
定时退出 — 到点（默认 05:01）认领 war3 窗口并 quit_game 退出回 KK 房间，执行一次后脚本结束。

用于挂机收尾（如平台每日重置后强制结束当前对局）。到点时：
- 无 war3 窗口（不在对局中）→ 跳过并结束
- 画面持续渲染（非读图，war3 读图单线程不产帧）→ 可安全触碰窗口：
  先统一客户区尺寸（检测区域按校准尺寸标定，尺寸未校准是标志未命中的
  最常见原因）→ 复检命中游戏内则 quit_game，命中结算页则回车确认，
  仍不命中存诊断截图跳过
- 帧流停滞且结算页命中（对局已自行结束待确认）→ 统一尺寸 → 回车确认回房间
- 帧流停滞至 in_game_wait 超时（疑似读图/卡死）→ 存诊断截图跳过并结束

多开用法（本机多个玩家各跑各的定时退出，互不干扰）：
    uv run python -m GameBot.runner.tasks.war3.jiubing2.others.timed_quit timed_quit_善木木
变体配置 tasks/others/timed_quit_<玩家名>.yaml 写 target_player、
[war3] bind_mode="background"（多开必须后台绑定；局内任务不写 [kk] bind_mode）：
- War3 侧按 `ppid(war3_pid) == kk_pid` 直接父进程比对认领（纯只读，
  读图期窗口零操作），kk_pid 未知时发聊天 token 自举
- 认领失败抛 ClaimError 终止任务，避免误操作另一账号窗口
启动要求：无（任意时刻可启动）
"""

import sys
import time
from datetime import datetime, timedelta

from GameBot.config import ConfigurationError, config, get_task_view, resolve_bind_cfg
from GameBot.inference import get_inference_client
from GameBot.runner import create_dm_client
from GameBot.runner.business.war3 import War3Business
from GameBot.runner.driver.wgc_capture import WgcCapture
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import ClaimError, StopTaskError, logger, setup_log_file
from GameBot.utils.exception_handler import CaptureError, setup_global_exception_hook


class TimedQuitTask:
    """定时退出任务：quit_time 到点时退出当前对局回 KK 房间，执行一次后结束。"""

    def __init__(self, cfg: dict, task_name: str = "war3.jiubing2.tasks.others.timed_quit"):
        self.task_cfg = cfg
        self.dm = create_dm_client()
        # 任务视图：沿 extends 链深合并（timed_quit → 变体）
        self.game_cfg = get_task_view(cfg, task_name)

        self.war3_cfg = self.task_cfg.get("war3", {})
        self.war3 = War3Business(self.dm, self.war3_cfg)

        # 多开认领：target_player 在变体 [this] 里配置，注入 war3 供认领链路读取
        self.target_player = self.game_cfg.get("target_player", "")
        self.war3.target_player = self.target_player
        self.war3.task_name = task_name

        self.quit_time = self._parse_quit_time(self.game_cfg.get("quit_time"))
        self.in_game_wait = float(self.game_cfg.get("in_game_wait", 120))

    @staticmethod
    def _parse_quit_time(value) -> datetime:
        """解析 quit_time 配置为一次性触发的退出时间（年月日时分）。

        支持 YAML 原生 datetime 或字符串 "YYYY-MM-DD HH:MM[:SS]"；
        兼容旧格式 HH:MM[:SS]（当日该时刻，已过则次日）。
        """
        if isinstance(value, datetime):
            return value.replace(microsecond=0)
        text = str(value or "").strip()
        if not text:
            return (datetime.now() + timedelta(days=1)).replace(hour=5, minute=1, second=0, microsecond=0)
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
        # 旧格式 HH:MM 兼容：当日时刻，已过排期次日
        for fmt in ("%H:%M:%S", "%H:%M"):
            try:
                t = datetime.strptime(text, fmt).time()
                now = datetime.now()
                today = now.replace(hour=t.hour, minute=t.minute, second=t.second, microsecond=0)
                return today if now <= today else today + timedelta(days=1)
            except ValueError:
                continue
        raise ConfigurationError(f"quit_time 格式无效: {text!r}，应为 YYYY-MM-DD HH:MM[:SS]")

    def _interruptible_wait(self, seconds: float):
        """可被停止信号中断的等待，检测到停止时抛出 StopTaskError。"""
        if self._stop_event is not None:
            if self._stop_event.wait(seconds):
                raise StopTaskError("用户请求停止任务")
        else:
            time.sleep(seconds)

    def _wait_until(self, fire_at: datetime):
        """分片可中断等待到触发时刻，周期上报倒计时。"""
        while True:
            remaining = (fire_at - datetime.now()).total_seconds()
            if remaining <= 0:
                return
            self._progress_callback(
                f"等待 {self.quit_time.strftime('%Y-%m-%d %H:%M:%S')} 退出 - 剩余 {int(remaining)}s"
            )
            self._interruptible_wait(min(30.0, remaining))

    def _poll_window_state(self, hwnd: int) -> str:
        """轮询窗口状态：rendering / end_screen / gone / timeout。

        war3 读图单线程不产帧：持续产帧即可安全触碰窗口，返回 rendering
        由上层先统一尺寸再做标志检测；帧流停滞（读图/卡死）只读等待，
        期间顺带检测静态结算页（对局自行结束的场景），超时返回 timeout。
        """
        deadline = time.time() + self.in_game_wait
        while True:
            if not self.war3._find_war3_hwnd():
                logger.info("war3 窗口已消失，本次无需退出")
                return "gone"
            if time.time() >= deadline:
                return "timeout"
            if self._war3_rendering(hwnd):
                return "rendering"
            # 帧停滞期的只读兜底：静态结算页无小地图信号，靠大图模板识别
            if self.war3.is_on_end_screen(hwnd):
                return "end_screen"

    def _war3_rendering(self, hwnd: int, seconds: float = 3.0) -> bool:
        """观察 seconds 秒内是否收到 ≥3 帧（画面持续渲染）。

        war3 读图单线程不产帧（见 AGENTS.md 踩坑记录），要求窗口内 ≥3 帧
        排除读图进度条偶发单帧误判；不产帧才是读图/卡死等不可触碰状态。
        """
        cap = WgcCapture.for_hwnd(hwnd)
        count_before = cap.frame_count()
        self._interruptible_wait(seconds)
        return cap.frame_count() - count_before >= 3

    def _redetect(self, hwnd: int, timeout: float = 5.0) -> str:
        """统一尺寸后短轮询复检：in_game / end_screen / unknown。

        检测区域按校准客户区标定，窗口未统一尺寸时模板匹配必然失败——
        resize 生效后复检才能得到真实状态。resize 会拆掉旧 WGC 会话
        （windows-capture 把 surface 重建视作窗口关闭），新会话取首帧
        有瞬时空窗，CaptureError 按"本轮不可用"继续轮询而非中断。
        """
        deadline = time.time() + timeout
        while True:
            try:
                if self.war3.is_in_game(hwnd):
                    return "in_game"
                if self.war3.is_on_end_screen(hwnd):
                    return "end_screen"
            except CaptureError:
                pass  # resize 后 WGC 会话重建的瞬时空窗，下轮重试
            if time.time() >= deadline:
                return "unknown"
            self._interruptible_wait(0.5)

    def _quit_once(self):
        """单次执行：认领 war3 窗口 → 确认窗口状态 → quit_game 回 KK 房间。"""
        try:
            hwnd = self.war3.find_game_window()
        except ClaimError as e:
            logger.info(f"到点未找到可认领的 war3 窗口（可能不在对局中）：{e}")
            return
        try:
            state = self._poll_window_state(hwnd)
            if state == "gone":
                return
            if state == "timeout":
                logger.warning(
                    f"war3 窗口 {self.in_game_wait:.0f}s 内帧流停滞（疑似读图/卡死）且结算页未命中，跳过本次退出"
                )
                self.dm.save_screenshot(label="timed_quit_timeout", force=True, hwnd=hwnd)
                return
            if state == "end_screen":
                # 结算页上 F10/E/Q 为无效键，quit_game 尾部会检测结算页并回车确认
                logger.info("检测到结算页（对局已自行结束），回车确认回 KK 房间")
            # 非读图（渲染中）或已确认结算页：先统一客户区尺寸再判定标志——
            # 检测区域按校准尺寸标定，尺寸未校准是标志未命中的最常见原因
            self.war3.set_client_size(hwnd)
            if state == "rendering":
                state = self._redetect(hwnd)
                if state == "in_game":
                    logger.info("统一客户区尺寸后检测到游戏内标志，执行退出")
                elif state == "end_screen":
                    logger.info("统一客户区尺寸后检测到结算页，回车确认回 KK 房间")
                else:
                    logger.warning("统一客户区尺寸后仍未检测到游戏内/结算页标志，跳过本次退出")
                    self.dm.save_screenshot(label="timed_quit_unknown", force=True, hwnd=hwnd)
                    return
            with self.dm.bind_window(hwnd, bind_cfg=resolve_bind_cfg(self.war3_cfg)):
                self.war3.quit_game()
        finally:
            # 窗口随 quit_game 销毁；跳过路径也需释放认领记录与窗口锁
            self.war3.release_war3_claim()

    def run(self, stop_event=None, progress_callback=None):
        self._stop_event = stop_event
        self._progress_callback = progress_callback or (lambda text: None)
        logger.info(
            f"定时退出任务启动：{self.quit_time.strftime('%Y-%m-%d %H:%M:%S')} 退出 war3"
            + (f"，目标玩家 {self.target_player}" if self.target_player else "")
        )
        try:
            fire_at = self.quit_time
            if fire_at <= datetime.now():
                # 退出时间已过：立即执行（用户意图是该时间前已退出，既已过点即补退）
                logger.info("退出时间已过点，立即执行退出")
            else:
                self._wait_until(fire_at)
            self._progress_callback("到点，执行退出")
            self._quit_once()
        except StopTaskError:
            logger.info("收到停止信号，停止定时退出")
        logger.info("定时退出任务结束")


def main():
    setup_global_exception_hook()
    # 命令行参数可指定变体配置名（如 timed_quit_善木木 认领指定玩家窗口）
    # 用法：python -m GameBot.runner.tasks.war3.jiubing2.others.timed_quit timed_quit_善木木
    task_name = "war3.jiubing2.tasks.others.timed_quit"
    if "-h" in sys.argv[1:] or "--help" in sys.argv[1:]:
        print("用法: python -m GameBot.runner.tasks.war3.jiubing2.others.timed_quit --profile <方案名或id>")
        sys.exit(0)
    from GameBot.config.profiles import entry_profile_setup

    profile, _positional = entry_profile_setup(config, sys.argv[1:], "others.timed_quit")
    cfg = config.load_task(task_name)
    if profile:
        logger.info(f"按方案启动: {profile['name']}（账号 {profile['account']}）")

    # 显示名动态计算：变体配置带 target_player 时拼上玩家名
    target_player = get_task_view(cfg, task_name).get("target_player", "")
    title = f"定时退出-{target_player}" if target_player else "定时退出"

    setup_log_file(title)
    logger.info(f"############################# {title} #############################")
    if task_name != "war3.jiubing2.tasks.others.timed_quit":
        logger.info(f"使用指定配置: {task_name}")

    # 预加载 OCR（认领自举需要 OCR，不需要宝箱和战斗模型）
    get_inference_client(load_chest=False, load_combat=False)

    def task_wrapper(stop_event, progress_callback=None):
        TimedQuitTask(cfg, task_name=task_name).run(stop_event=stop_event, progress_callback=progress_callback)

    run_with_float_window(
        title, task_wrapper, countdown_seconds=5, float_cfg=cfg.get("base", {}).get("float_window", {})
    )


if __name__ == "__main__":
    main()
