"""
风龙挂机 — 图色检测技能图标，就绪即放。

WindDragonTask 是通用挂机基类：进循环后只轮询施放技能 + 定时喂宠物，
不做走位/开 boss 等操作；子类（如圣骑士风龙 PaladinWindDragonTask）
通过模板方法扩展——_load_params/_init_state 增量读配与状态，
_prepare/_loop_extra 扩展挂机前准备与每轮附加检测。

不做按键计时：轮询各技能图标，图标与就绪态图片匹配（未变灰）即施放；
冷却中图标变灰不匹配则跳过。被控制/沉默吞掉的按键，待控制结束后
图标恢复就绪态，下一轮检测自然补上，无需额外重试逻辑。

技能格坐标由 skill_panel 配置（first_coords + gap）计算，依赖统一窗口尺寸。
配置见 tasks/wind_dragon/wind_dragon.toml。
"""

from __future__ import annotations

import sys
import time

from GameBot.config import config, get_task_view, resolve_bind_cfg
from GameBot.runner.business.war3 import War3Business
from GameBot.runner.business.war3.jiubing2 import CombatHelper, GameUI, ItemTable, get_inventory_hotkeys
from GameBot.runner.driver import create_dm_client
from GameBot.runner.ui import run_with_float_window
from GameBot.utils import StopTaskError, logger, setup_global_exception_hook, setup_log_file


class WindDragonTask:
    """风龙挂机基类 — 图色检测技能就绪即放，定时喂宠物。

    整体是"多轮同一子流程"：外层一轮 = _prepare + _cast_phase；
    _round_over 命中即结束本轮回外层重新准备，首开与重开不区分。

    子类差异化模板方法（均可覆写，基类为空实现或基础实现）：
    - _load_params：读取 [this] 段任务参数（子类 super() 后追加自有参数）
    - _init_state：初始化运行时状态（子类 super() 后追加自有状态）
    - _prepare：每轮开始前的准备（走位/开 boss 等）
    - _round_over：本轮施法是否结束（裂隙重现等），默认恒 False
    """

    DEFAULT_TASK_NAME = "war3.jiubing2.tasks.wind_dragon.wind_dragon"
    DISPLAY_NAME = "风龙挂机"

    def __init__(
        self,
        cfg: dict,
        task_name: str = None,
        stop_event=None,
        progress_callback=None,
        progress_lines_callback=None,
        dm=None,
    ):
        task_name = task_name or self.DEFAULT_TASK_NAME
        self.full_cfg = cfg
        # 任务视图：沿 extends 链深合并，变体不写的参数自动从基任务继承
        self.cfg = get_task_view(cfg, task_name)
        self.dm = dm or create_dm_client()
        self._stop_event = stop_event
        self._progress_callback = progress_callback or (lambda text: None)
        self._progress_lines_callback = progress_lines_callback

        # 业务对象装配（配置均来自任务依赖闭包）
        self.war3_cfg = cfg.get("war3", {})
        self.hero_cfg = cfg.get("hero", {})
        self.war3 = War3Business(self.dm, self.war3_cfg)
        # target_player 在变体 [this] 里配置，注入 war3 做多开窗口认领
        self.war3.target_player = self.cfg.get("target_player", "")
        self.war3.task_name = task_name
        self.ui = GameUI(self.dm, self.war3_cfg, self.hero_cfg, self.full_cfg, self.war3)
        self.combat = CombatHelper(self.dm, self.war3_cfg, self.hero_cfg, self.full_cfg, self.war3)
        # 物品表：代码按 key 引用物品（禁止写数字 id）
        self._pet_food = ItemTable.from_cfg(cfg).item("pet_food")

        self.skills = self._resolve_skills()
        self._load_params()
        self._init_state()

    # ── 参数与状态（子类增量覆写） ──────────────────────────

    def _load_params(self):
        """读取 [this] 段任务参数。"""
        # 就绪延迟（秒）：图标检测就绪后等待该时长二次确认再施放；
        # 图标在 CD 末尾会提前近似就绪态，防抖可减少提前施放吞键
        self.ready_delay = self.cfg.get("ready_delay", 0.3)
        # 施放后等图标变灰的上限（秒），即两次施放的最小间隔；变灰即提前返回。
        # 注意图标变灰存在施法动画/UI 延迟（实测可达 ~2s），调太小会让下一键
        # 落在上一技能动画内
        self.cast_settle = self.cfg.get("cast_settle", 0.5)
        self.poll_interval = self.cfg.get("poll_interval", 0.2)
        # 施放确认窗口（秒）：按键到图标变灰存在施法动画/UI 延迟，窗口内需大于
        # 技能最大变灰延迟；超时仍未变灰才判定按键被吞（被控制/未生效），重按
        self.cast_confirm_time = self.cfg.get("cast_confirm_time", 2.0)
        self.gray_confirm_delay = self.cfg.get("gray_confirm_delay", 0.06)
        self.cast_watch_interval = self.cfg.get("cast_watch_interval", 0.05)
        self.f1_min_interval = self.cfg.get("f1_min_interval", 0.6)
        self.reselect_idle_time = self.cfg.get("reselect_idle_time", 5)
        self.icon_sim = self.cfg.get("icon_sim", 0.9)
        self.icon_delta_color = self.cfg.get("icon_delta_color", "202020")
        self.icon_search_half = self.cfg.get("icon_search_half", [40, 30])
        # "喂宠物的时间是否到了"的检测间隔（秒），0 表示关闭；实际喂食间隔
        # 由 jiubing2.toml [pet].feeding_interval（分钟）控制
        self.pet_feed_interval = self.cfg.get("pet_feed_interval", 0)
        # 最大轮数（0=不限）：一轮 = _prepare + _cast_phase；
        # 圣骑风龙一轮即一只 boss，用于限制打 boss 次数
        self.max_times = self.cfg.get("loop", {}).get("count", 0)

    def _init_state(self):
        """初始化运行时状态。"""
        # 上次喂食时刻（wall clock）：由 combat.feed_pet 读写，约定字段
        self.pet_feed_time = time.time()
        self._feed_count = 0
        self._next_feed_check = 0.0  # 下次喂宠检测时刻（monotonic）

        self._last_f1 = 0.0  # 上次按 F1 时刻（防双击跳镜头）
        self._last_cast = 0.0  # 上次施放成功时刻
        self._last_idle_f1 = 0.0  # 上次空闲 F1 重选时刻
        self._cast_counts = {}  # key -> 按键次数
        self._round_no = 0  # 当前轮次（run_core 每轮递增，浮窗进度显示用）
        # key -> 施放确认截止时间：施放后必须观察到图标变灰一次才算生效；
        # 窗口内需大于图标变灰延迟（施法动画/UI 延迟），超时未变灰判吞键重按
        self._confirm_deadline = {}
        self.client_center = None  # 客户区中心（target_coords="center" 用）

    # ── 基础 ─────────────────────────────────────────────

    def _check_stop(self):
        """检测到停止信号时抛出 StopTaskError。"""
        if self._stop_event is not None and self._stop_event.is_set():
            raise StopTaskError("用户请求停止任务")

    def _interruptible_wait(self, seconds: float):
        """可被停止信号中断的等待，检测到停止时抛出 StopTaskError。"""
        if self._stop_event is not None:
            if self._stop_event.wait(seconds):
                raise StopTaskError("用户请求停止任务")
        else:
            time.sleep(seconds)

    def _resolve_skills(self) -> list:
        """任务技能列表与英雄技能池合并：this.skills 按 skill（技能名，对应 hero.skills
        的 desc）引用，key/name/image/targeted 自动带出，任务侧只需写 grid、
        target_coords 等差异项；旧格式的数值 id 仍兼容。"""
        pool = self.hero_cfg.get("skills", [])
        by_name = {s.get("desc"): s for s in pool if s.get("desc")}
        by_name_key = {
            (s.get("desc"), str(s.get("key", "")).lower()): s for s in pool if s.get("desc") and s.get("key")
        }
        by_id = {s.get("id"): s for s in pool if s.get("id") is not None}
        skills = []
        for s in self.cfg.get("skills", []):
            base = None
            # 技能池按快捷键分组重复定义时（如构造师组合技能可落任意格子），
            # 任务侧同时给出 skill 与 key，优先按 desc+key 精确匹配格子条目
            if s.get("skill") and s.get("key"):
                base = by_name_key.get((s["skill"], str(s["key"]).lower()))
            if base is None:
                base = by_name.get(s.get("skill")) or by_id.get(s.get("id"))
            if not base and not (s.get("key") and s.get("image") and s.get("grid")):
                logger.warning(
                    f'技能 "{s.get("skill") or s.get("id")}" 未在英雄技能池中找到，且缺少 key/image/grid，跳过'
                )
                continue
            merged = {**base, **s}
            merged["key"] = str(merged.get("key", "")).lower()
            # 面板格子：键位布局游戏固定（jiubing2.toml skill_panel.key_grid），按 key 带出；
            # 任务/池条目显式 grid 优先（特殊布局英雄可覆盖）
            if not merged.get("grid"):
                key_grid = self.full_cfg.get("war3", {}).get("jiubing2", {}).get("skill_panel", {}).get("key_grid", {})
                grid = key_grid.get(merged["key"].upper())
                if grid:
                    merged["grid"] = grid
            merged["name"] = merged.get("name") or merged.get("desc") or merged["key"].upper()
            merged["targeted"] = merged.get("targeted", merged.get("target_type", "self") != "self")
            skills.append(merged)
        no_image = [s["name"] for s in skills if not s.get("image")]
        if no_image:
            logger.warning(f"以下技能缺少就绪态图标 image，无法检测将永远不就绪：{no_image}")
        return skills

    def _reselect_hero(self):
        """按 F1 重选英雄（施放前必调）；距上次 F1 不足 f1_min_interval 时直接跳过——
        英雄仍处于选中状态，无需等待重按，既省 ~1s 又避免双击 F1 跳镜头。"""
        elapsed = time.monotonic() - self._last_f1
        if elapsed < self.f1_min_interval:
            return
        self.dm.key_press_char("F1")
        self._last_f1 = time.monotonic()
        # F1 与后续技能键之间用 general_time，间隔太短游戏可能丢键
        self._interruptible_wait(self.war3_cfg.get("general_time", 0.3))

    # ── 技能检测与施放 ────────────────────────────────────

    def _icon_area(self, skill: dict) -> list:
        """技能格中心的图标检测区域 [x1, y1, x2, y2]（客户区坐标）。"""
        cx, cy = self.ui.get_skill_coords(*skill["grid"])
        hw, hh = self.icon_search_half
        return [cx - hw, cy - hh, cx + hw, cy + hh]

    def _is_ready(self, skill: dict) -> bool:
        """图标与就绪态图片匹配 = 冷却完毕可施放；不匹配（变灰/扫层）= 冷却中。"""
        image = skill.get("image")
        if not image:
            return False  # 未配置就绪态图标（启动时已告警），视为永不就绪
        index, _, _ = self.dm.find_pic(
            *self._icon_area(skill),
            image,
            sim=self.icon_sim,
            delta_color=self.icon_delta_color,
        )
        return index != -1

    def _target_coords(self, skill: dict):
        """指向性技能目标坐标：技能级 target_coords（动作差异项，一般不需要）→
        任务级 cast_target_coords（本任务施放瞄准点）→ "center"/缺省取客户区中心。"""
        coords = skill.get("target_coords") or self.cfg.get("cast_target_coords")
        if coords == "center" or not coords:
            return self.client_center
        return coords

    def _cast(self, skill: dict):
        """施放一次技能。

        - self_cast：Alt+技能键 自我施放，完全不碰鼠标，免疫视角偏移（推荐用于
          可对自己/友军施放的指向性技能）
        - 其余：F1 重选英雄 → 按键 → 指向性技能则移动并点击目标
        """
        key_time = self.war3_cfg.get("key_time", 0.1)
        key = skill["key"]
        self_cast = skill.get("self_cast", False)
        targeted = skill.get("targeted") and not self_cast

        self._reselect_hero()

        if self_cast:
            # Alt+技能键 = war3 自我施放
            self.dm.key_down_char("alt")
            self._interruptible_wait(key_time)
            self.dm.key_press_char(key)
            self.dm.key_up_char("alt")
        else:
            self.dm.key_press_char(key)
            if targeted:
                self._interruptible_wait(key_time)
                self.dm.move_to(*self._target_coords(skill))
                self._interruptible_wait(key_time)
                self.dm.left_click()
        self._cast_counts[key] = self._cast_counts.get(key, 0) + 1
        now = time.monotonic()
        self._last_cast = now
        # 进入施放确认：需观察到图标变灰一次才算生效，防止变灰延迟导致重复施放
        self._confirm_deadline[key] = now + self.cast_confirm_time
        logger.info(f"施放 {skill['name']}（第 {self._cast_counts[key]} 次）")

    # ── 喂宠物与状态汇报 ──────────────────────────────────

    def _feed_pet(self):
        """喂宠物；feed_pet 内部按 [pet].feeding_interval 节流并更新 pet_feed_time。

        先按 F1 确保英雄选中——背包物品快捷键要求持有物品的 Unit 处于选中状态。
        """
        self._reselect_hero()
        old_feed_time = self.pet_feed_time
        self.combat.feed_pet(self, self._stop_event)
        # pet_feed_time 变化 = 本轮实际发生了喂食
        if self.pet_feed_time != old_feed_time:
            self._feed_count += 1

    def _tick_feed_pet(self):
        """到检测间隔则尝试喂宠物一次。"""
        if self.pet_feed_interval <= 0 or time.monotonic() < self._next_feed_check:
            return
        self._feed_pet()
        self._next_feed_check = time.monotonic() + self.pet_feed_interval

    def _report_lines(self):
        """刷新浮窗多行状态：各技能施放次数。"""
        if not self._progress_lines_callback:
            return
        lines = []
        if self._round_no:
            total = f"/{self.max_times}" if self.max_times > 0 else ""
            lines.append(f"轮次：第 {self._round_no}{total} 轮")
        lines += [f"{skill['name']}：{self._cast_counts.get(skill['key'], 0)} 次" for skill in self.skills]
        if self.pet_feed_interval > 0:
            lines.append(f"喂宠物：{self._feed_count} 次")
        self._progress_lines_callback(lines)

    # ── 施法轮询 ──────────────────────────────────────────

    def _stable_ready(self, skill: dict) -> bool:
        """就绪防抖：等 ready_delay 后二次确认图标仍就绪。

        图标在 CD 末尾会提前近似就绪态、施法动画也可能闪帧假就绪；
        稳定确认再按键可减少吞键与无效重按。
        """
        logger.debug(f"{skill['name']} 图标就绪，防抖 {self.ready_delay}s 后二次确认")
        self._interruptible_wait(self.ready_delay)
        if self._is_ready(skill):
            return True
        logger.debug(f"{skill['name']} 二次确认未命中（假就绪/已变灰），本轮不施放")
        return False

    def _gray_confirmed(self, skill: dict) -> bool:
        """变灰确认：间隔后二次检查仍未命中才算进入 CD（找图偶发漏检，单次不算数）。"""
        self._interruptible_wait(self.gray_confirm_delay)
        return not self._is_ready(skill)

    def _poll_and_cast(self, skill: dict) -> bool:
        """检测单个技能：先结清施放确认，就绪稳定即放；返回本轮是否施放。"""
        key = skill["key"]
        ready = self._is_ready(skill)

        deadline = self._confirm_deadline.get(key)
        if deadline is not None:
            if not ready and self._gray_confirmed(skill):
                # 图标连续两次变灰，确认技能真实放出进入 CD
                del self._confirm_deadline[key]
                return False
            if time.monotonic() < deadline:
                # 确认窗口内图标仍就绪：施放后到变灰存在动画/UI 延迟（实测 ~2s），
                # 此时重按会落在冷却中的技能上——等窗口结束再判吞键
                return False
            # 窗口结束仍未变灰 → 判定按键被吞（提前于冷却结束/被控制），重按
            del self._confirm_deadline[key]
            logger.warning(f"{skill['name']} 按键疑似被吞（未观察到变灰），重新施放")

        if not ready:
            return False
        # 就绪防抖：图标在 CD 末尾会提前近似就绪态，稳定确认再按键
        if not self._stable_ready(skill):
            return False
        self._cast(skill)
        return True

    def _wait_gray(self, skill: dict):
        """施放后等该技能图标变灰（确认进入 CD），上限 cast_settle。

        变灰 = 本次施放已生效，此时再放下一技能不会被吞；提前返回替代固定
        后摇，缩短连环施放间隔。观察到变灰顺便结清确认记录；超时未变灰则
        保留确认，由 _poll_and_cast 的吞键判定逻辑处理。
        """
        deadline = time.monotonic() + self.cast_settle
        while time.monotonic() < deadline:
            if not self._is_ready(skill) and self._gray_confirmed(skill):
                self._confirm_deadline.pop(skill["key"], None)
                return
            self._interruptible_wait(self.cast_watch_interval)

    def _cast_ready_skills(self) -> bool:
        """轮询各技能图标，就绪即放；返回本轮是否施放过技能。"""
        casted = False
        for skill in self.skills:
            self._check_stop()
            if self._poll_and_cast(skill):
                casted = True
                # 后摇：等本次图标变灰再放下一技能
                self._wait_gray(skill)
        return casted

    def _idle_reselect(self):
        """长时间无任何技能就绪，可能英雄选中丢失，按一次 F1 兜底。"""
        now = time.monotonic()
        if (
            self.reselect_idle_time > 0
            and now - self._last_cast >= self.reselect_idle_time
            and now - self._last_idle_f1 >= self.reselect_idle_time
        ):
            self._reselect_hero()
            self._last_idle_f1 = now

    # ── 子类扩展钩子 ──────────────────────────────────────

    def _prepare(self):
        """每轮开始前的准备（首轮 = 开局；子类覆写：走位/开 boss 等）。"""
        pass

    def _round_over(self) -> bool:
        """本轮施法阶段是否该结束（子类覆写：裂隙重现等条件），默认永不结束。"""
        return False

    # ── 主流程 ──────────────────────────────────────────

    def _cast_phase(self):
        """内层施法循环：轮次结束判定/喂宠/技能轮询；
        _round_over 命中则返回，外层重新执行 _prepare 进入下一轮。"""
        while True:
            self._check_stop()
            if self._round_over():
                return
            self._tick_feed_pet()

            casted = self._cast_ready_skills()
            self._report_lines()

            if not casted:
                self._idle_reselect()
                self._interruptible_wait(self.poll_interval)

    def run_core(self, hwnd):
        """核心循环 — 假设窗口已绑定。

        外层一轮 = _prepare（走位/开 boss 等）+ _cast_phase（施法轮询）。
        基类 _prepare 为空、_round_over 恒 False，即单轮无限施法；
        子类（圣骑）裂隙重现时结束本轮，回外层重新走位开 boss。
        """
        self.war3.set_client_size(hwnd)
        x1, y1, x2, y2 = self.dm.get_client_rect(hwnd)
        self.client_center = [(x2 - x1) // 2, (y2 - y1) // 2]
        self._last_cast = time.monotonic()

        # 喂宠物计时从进挂机循环起算，首次喂食在 feeding_interval 后触发
        self.pet_feed_time = time.time()
        self._next_feed_check = time.monotonic() + self.pet_feed_interval

        skill_names = "、".join(f"{s['key'].upper()}{s.get('name', '')}" for s in self.skills)
        logger.info(f"{self.DISPLAY_NAME}开始：技能 {skill_names}，客户区中心 {self.client_center}")

        while True:
            self._round_no += 1
            self._prepare()
            self._cast_phase()
            if 0 < self.max_times <= self._round_no:
                logger.info(f"已达最大轮数 {self.max_times}，{self.DISPLAY_NAME}结束")
                return

    def _bind_cfg(self) -> dict:
        """绑定参数（按 war3.bind_mode 选择前台/后台参数表）。"""
        bind_cfg = resolve_bind_cfg(self.war3_cfg)
        if bind_cfg.get("bind_mode") == "background":
            logger.info(f"使用后台绑定: {bind_cfg}")
        return bind_cfg

    def run(self):
        """主入口 — 查找窗口、绑定、统一窗口尺寸、运行挂机循环。"""
        if not self.skills:
            logger.error("未配置技能列表（this.skills）")
            return

        if self.pet_feed_interval > 0 and not get_inventory_hotkeys(self.hero_cfg, self._pet_food.id):
            logger.warning(f"未装备{self._pet_food.name}，定时喂宠物将不会生效")

        hwnd = self.war3.prepare_game_window()
        if not hwnd:
            logger.error("未找到 war3 窗口")
            return

        with self.dm.bind_window(hwnd, bind_cfg=self._bind_cfg()):
            self.run_core(hwnd)

        summary = "，".join(f"{k.upper()} {v} 次" for k, v in self._cast_counts.items())
        logger.info(f"{self.DISPLAY_NAME}结束：{summary or '无施放'}")


def run_task_entry(task_cls):
    """风龙系任务模块入口公共逻辑：解析变体参数 → 加载配置 → 浮窗倒计时启动。

    命令行参数可指定变体配置名（如 wind_dragon_善木木 认领指定玩家窗口），
    用法：python -m <任务模块> <变体配置名>
    """
    setup_global_exception_hook()
    task_name = task_cls.DEFAULT_TASK_NAME
    if "-h" in sys.argv[1:] or "--help" in sys.argv[1:]:
        print("用法: python -m <任务模块> --profile <方案名或id>")
        sys.exit(0)
    from GameBot.config.profiles import entry_profile_setup

    task_key = ".".join(task_cls.DEFAULT_TASK_NAME.split(".")[-2:])
    profile, _positional = entry_profile_setup(config, sys.argv[1:], task_key)
    cfg = config.load_task(task_name)
    if profile:
        logger.info(f"按方案启动: {profile['name']}（账号 {profile['account']}）")

    display_name = task_cls.DISPLAY_NAME
    setup_log_file(display_name)
    logger.info(f"############################# {display_name} #############################")
    if task_name != task_cls.DEFAULT_TASK_NAME:
        logger.info(f"使用指定配置: {task_name}")

    def task_wrapper(stop_event, progress_callback=None, **kwargs):
        task_cls(
            cfg,
            task_name=task_name,
            stop_event=stop_event,
            progress_callback=progress_callback,
            progress_lines_callback=kwargs.get("progress_lines_callback"),
        ).run()

    run_with_float_window(
        display_name,
        task_wrapper,
        countdown_seconds=5,
        float_cfg=cfg.get("base", {}).get("float_window", {}),
    )


def main():
    run_task_entry(WindDragonTask)


if __name__ == "__main__":
    main()
