"""
局内特殊任务 — 节日活动局内编排脚本。
英雄起始位置：局内任意位置；钓鱼阶段会先通过传送卷轴把英雄重置到目标区域。
流程：每日声望（黑石城 + 森之城）→ 自动寻路移动到所选鱼点 → 钓鱼 N 次抛竿。
配置仅通过一次 config.load_task("war3.jiubing2.tasks.festival.ingame_special") 加载，
依赖闭包含 tasks.reputation.daily_reputation 与 tasks.others.fishing（及其传递依赖）。
YAML 中用绝对寻址节点（如 war3.jiubing2.tasks.others.fishing）直接给子任务节点
打补丁，合并阶段即生效，无需代码搬运。
"""

import copy
import sys

from GameBot.config import config, get_task_view
from GameBot.runner.business.war3.jiubing2 import EntityRegistry, inventory_travel_item_keys
from GameBot.runner.tasks.war3.jiubing2.others.fishing import FishingTask
from GameBot.runner.tasks.war3.jiubing2.reputation.daily_reputation import DailyReputationTask
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import logger, setup_log_file
from GameBot.utils.exception_handler import setup_global_exception_hook


class IngameSpecialTask:
    """局内特殊任务 — 顺序编排：每日声望 → 配置化旅行至所选鱼点 → 钓鱼。"""

    def __init__(self, cfg: dict, task_name: str = "war3.jiubing2.tasks.festival.ingame_special"):
        # 任务视图：沿 extends 链深合并（ingame_special → 变体）
        self.cfg = get_task_view(cfg, task_name)
        # 先透传 target_player 到子任务命名空间，再以生效配置构造子任务
        self.full_cfg = self._apply_overrides(cfg)
        # 钓鱼点旅行方案：构造时即校验（早于创建大漠客户端），配置错误/路线不可用在声望流程开始前报错终止
        self.fishing_spot = self._selected_fishing_spot()
        if self.cfg.get("orchestration", {}).get("fishing", {}).get("enabled", True):
            self._validate_fishing_travel()
        self.daily = DailyReputationTask(self.full_cfg)
        self.nav = self.daily.forest.nav
        # 复用黑石城声望的大漠客户端和业务对象，避免多占一个 dm_bridge 子进程
        self.dm = self.daily.blackstone.dm
        self.war3 = self.daily.blackstone.war3
        self.war3.task_name = task_name
        self.war3_cfg = self.full_cfg.get("war3", {})

    @property
    def task_name(self) -> str:
        return self.cfg.get("name", "局内特殊任务")

    def _apply_overrides(self, cfg: dict) -> dict:
        """target_player 透传到子任务命名空间，返回深拷贝配置。

        子任务参数覆盖已由 YAML 绝对寻址节点在合并阶段完成；
        target_player 是运行时身份（非配置语义），由编排层统一下发：
        声望子任务经 _parent_cfg 兜底读取，钓鱼子任务经 fishing 段读取。
        """
        effective = copy.deepcopy(cfg)
        tasks = effective["war3"]["jiubing2"]["tasks"]
        target_player = self.cfg.get("target_player")
        if target_player:
            tasks["reputation"]["daily_reputation"]["target_player"] = target_player
            tasks["others"]["fishing"]["target_player"] = target_player
        return effective

    def run(self, stop_event=None, progress_callback=None, progress_lines_callback=None):
        orchestration = self.cfg.get("orchestration", {})
        enable_reputation = orchestration.get("reputation", {}).get("enabled", True)
        enable_fishing = orchestration.get("fishing", {}).get("enabled", True)
        logger.info(
            f"{self.task_name}开始（每日声望={'开' if enable_reputation else '关'}，"
            f"钓鱼={'开' if enable_fishing else '关'}）"
        )

        # 多行进度：声望两行由 DailyReputationTask 维护，钓鱼行由本层维护
        rep_lines: list = []
        fishing_line: list = []

        def _emit_lines():
            if progress_lines_callback is not None:
                progress_lines_callback(rep_lines + fishing_line)

        def _rep_lines_cb(lines):
            rep_lines[:] = lines
            _emit_lines()

        def _fishing_cb(text):
            fishing_line[:] = [f"钓鱼：{text}"]
            _emit_lines()
            if progress_callback is not None:
                progress_callback(text)

        if enable_fishing:
            # 预置钓鱼行占位，让三行从一开始就显示
            fishing_cfg = self.full_cfg["war3"]["jiubing2"]["tasks"]["others"]["fishing"]
            fishing_line.append(f"钓鱼：抛竿 0/{fishing_cfg.get('loop', {}).get('count', 350)}")
            _emit_lines()

        # 1) 每日声望：黑石城（城门骚扰 ×N）→ 转场 → 森之城（迅猛野兽 ×N）
        if enable_reputation:
            self.daily.run(stop_event=stop_event, progress_lines_callback=_rep_lines_cb)

        # 2) 传送卷轴 + 导航路线移动至所选鱼点 → 钓鱼循环
        if enable_fishing and (stop_event is None or not stop_event.is_set()):
            fishing_line[:] = ["钓鱼：前往钓鱼点"]
            _emit_lines()
            self._travel_to_fishing_spot(stop_event)
            FishingTask(
                self.full_cfg,
                stop_event=stop_event,
                progress_callback=_fishing_cb,
                dm=self.dm,
            ).run()

        logger.info(f"{self.task_name}结束")

    def _selected_fishing_spot(self) -> dict:
        """读取当前选中的钓鱼点方案；selected 缺省时兼容第一个方案。"""
        fishing_cfg = self.cfg.get("orchestration", {}).get("fishing", {})
        spots = fishing_cfg.get("spots")
        if not isinstance(spots, list) or not spots:
            raise RuntimeError("声望钓鱼未配置 orchestration.fishing.spots")
        selected = fishing_cfg.get("selected")
        for spot in spots:
            if isinstance(spot, dict) and spot.get("key") == selected:
                return spot
        if selected:
            raise RuntimeError(f"未知钓鱼点 selected={selected!r}")
        return spots[0]

    def _validate_fishing_travel(self):
        """启动前校验钓鱼目的地，并按当前背包旅行物品预检自动寻路。"""
        registry = EntityRegistry.from_cfg(self.full_cfg)
        destination = self.fishing_spot.get("destination")
        state = registry.parse_state(destination)
        self._fishing_route_dest = registry.display(state)
        allowed_items = inventory_travel_item_keys(self.full_cfg.get("hero", {}), registry.items)
        self._fishing_path = registry.find_path("ingame.*", state, allowed_items=allowed_items)

    def _travel_to_fishing_spot(self, stop_event):
        """自动寻路前往所选钓鱼点。"""
        label = self.fishing_spot.get("label", "钓鱼点")
        logger.info(f"前往钓鱼点：{label}（{self._fishing_route_dest}）")
        self.nav.travel_to(
            self.fishing_spot["destination"],
            start="ingame.*",
            stop_event=stop_event,
            label=f"前往{label}",
        )


def main():
    setup_global_exception_hook()
    # 命令行参数可指定变体配置名（如 ingame_special_善木木 认领指定玩家窗口）
    # 用法：python -m GameBot.runner.tasks.war3.jiubing2.festival.ingame_special ingame_special_善木木
    task_name = "war3.jiubing2.tasks.festival.ingame_special"
    if "-h" in sys.argv[1:] or "--help" in sys.argv[1:]:
        print("用法: python -m GameBot.runner.tasks.war3.jiubing2.festival.ingame_special --profile <方案名或id>")
        sys.exit(0)
    from GameBot.config.profiles import entry_profile_setup

    profile, _positional = entry_profile_setup(config, sys.argv[1:], "festival.ingame_special")
    cfg = config.load_task(task_name)
    if profile:
        logger.info(f"按方案启动: {profile['name']}（账号 {profile['account']}）")

    # 显示名动态计算：变体配置带 target_player 时拼上玩家名
    target_player = get_task_view(cfg, task_name).get("target_player", "")
    title = f"局内特殊-{target_player}" if target_player else "局内特殊任务"

    setup_log_file(title)
    logger.info(f"############################# {title} #############################")
    if task_name != "war3.jiubing2.tasks.festival.ingame_special":
        logger.info(f"使用指定配置: {task_name}")

    def task_wrapper(stop_event, progress_callback=None, progress_lines_callback=None):
        IngameSpecialTask(cfg, task_name=task_name).run(
            stop_event=stop_event,
            progress_callback=progress_callback,
            progress_lines_callback=progress_lines_callback,
        )

    run_with_float_window(
        title, task_wrapper, countdown_seconds=5, float_cfg=cfg.get("base", {}).get("float_window", {})
    )


if __name__ == "__main__":
    main()
