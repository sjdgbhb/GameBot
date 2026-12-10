"""输入控制 — 从 war3.py 拆分。

包含 War3Business 的输入操作 mixin：消息发送、英雄居中、移动点击、
传送行走、背包物品使用、框选等。
"""

import threading
import time
from typing import Optional

from GameBot.utils import StopTaskError, logger


class InputControllerMixin:
    """War3Business 的输入操作 mixin。

    依赖 self.dm（DmClient）和 self.war3_cfg（dict）。
    """

    def interruptible_wait(self, seconds: float, stop_event: Optional[threading.Event] = None) -> bool:
        """可中断等待。stop_event 设置时抛出 StopTaskError 中断执行流，否则等待结束后返回 False。

        有 stop_event 时用 event.wait(timeout) 阻塞最多 seconds 秒（被设置即提前返回），
        检测到停止信号后抛 StopTaskError，让异常沿调用栈向上传播，无需调用方手动检查。
        无 stop_event 时直接 sleep。
        """
        if stop_event is not None:
            if stop_event.wait(timeout=seconds):
                raise StopTaskError("用户请求停止任务")
            return False
        time.sleep(seconds)
        return False

    def send_msg(self, msg: str, is_all: bool = False, stop_event: Optional[threading.Event] = None):
        """
        向游戏里发送消息。文本用大漠 SendString 一次性投递到绑定窗口，
        是消息级注入，不经过系统输入法，也不受前台/后台绑定模式影响。
        :param msg: 消息文本（如 -delh）
        :param is_all: 默认发送给盟友
        :param stop_event: 停止事件，设置时中断等待
        :return:
        """
        # 给前一个按键（如收竿 s）留出被游戏处理的时间：
        # 后台模式下消息投递有延迟，若开聊天框时该按键才被消化，会误入聊天框
        self.interruptible_wait(self.war3_cfg["interface_switch_time"], stop_event)
        if is_all:
            self.dm.key_down_char("shift")
            self.interruptible_wait(0.1, stop_event)
            self.dm.key_down_char("enter")
            self.interruptible_wait(0.1, stop_event)
            self.dm.key_up_char("enter")
            self.interruptible_wait(0.1, stop_event)
            self.dm.key_up_char("shift")
        else:
            self.dm.key_press_char("enter")
        self.interruptible_wait(0.1, stop_event)
        # 清除聊天框内可能残留的误入字符（退格对未打开的聊天框无副作用）
        for _ in range(5):
            self.dm.key_press_char("back")
            self.interruptible_wait(0.03, stop_event)
        self.dm.send_string(msg)
        self.interruptible_wait(0.1, stop_event)
        self.dm.key_press_char("enter")

    # ── 英雄选中状态管理 ────────────────────────────────────────────
    # war3 特性：几乎所有英雄操作（移动/技能/物品/交互）都要求英雄处于选中状态。
    # 选中状态无法从游戏观测，这里按三态记账（unknown/selected/dirty）+ TTL 保险：
    # 已选中且未过期时 ensure 零成本跳过，其余情况重按 F1。
    # 单击 F1 只选中不居中（双击才居中，但双击要求同键连按，
    # 指令流中两次 F1 之间必有其他输入，不构成双击）。

    def ensure_hero_selected(self, stop_event: Optional[threading.Event] = None):
        """确保英雄处于选中状态；未选中/状态未知/记账过期时按 F1 重选。

        所有发向英雄的指令原语（移动点击/物品键/传送交互）在内部调用，
        调用方不需要也不应该自行补 F1。节流靠记账而非固定间隔：状态新鲜时零成本。

        关于双击居中：war3 里双击 F1 会把镜头居中回英雄，但双击判定要求同一键
        连续按——两次 F1 之间穿插任何其他操作（技能键/点击）都不构成双击。
        指令流中两次 ensure 之间几乎必然夹着指令输入，故不设时间间隔约束；
        仅当中间输入全部丢键时才可能相邻，概率极低且代价可接受。
        """
        now = time.monotonic()
        ttl = float(self.war3_cfg.get("hero_select_ttl", 30.0))
        state = getattr(self, "_hero_selection", None)
        if state is not None and state[0] == "selected" and now - state[1] < ttl:
            return
        self.dm.key_press_char("F1")
        # F1 与后续按键之间必须留 general_time，间隔太短游戏会丢键
        self.interruptible_wait(self.war3_cfg.get("general_time", 0.3), stop_event)
        self._hero_selection = ("selected", now)

    def mark_hero_selection_dirty(self):
        """左键点选单位/框选等可能改变选中目标的操作后调用：下一英雄指令前会重按 F1。"""
        self._hero_selection = ("dirty", time.monotonic())

    def left_click(self, stop_event: Optional[threading.Event] = None):
        """游戏窗口内左键点击（在当前鼠标位置），并把英雄选中记账标脏。

        war3 中左键点中任何单位都会把选中切换过去，而点击是否落在预期目标上无法验证：
        - UI 点击：若面板没按预期打开或坐标漂移，这一击就落在游戏世界里；
        - 施法/用物品的目标确认点击：若按键未生效（丢键/冷却/未选中），游戏根本没
          进入 targeting 模式，这一击就是普通模式点击，点中施法目标即切走选中。
        因此除小地图点击（widget 只切视角，结构上无法选中单位）外，游戏窗口内
        所有左键都必须走本原语，让下一英雄指令前自动重按 F1。
        """
        self.dm.left_click()
        self.mark_hero_selection_dirty()

    def _note_hero_selected(self):
        """本层已执行过选英雄操作（center_hero/ensure）时更新记账。"""
        self._hero_selection = ("selected", time.monotonic())

    def center_hero(self, char: str = "F1"):
        """双击F1将视角居中到英雄"""
        self.dm.key_press_char(char)
        time.sleep(0.05)
        self.dm.key_press_char(char)
        self._note_hero_selected()

    def _check_stop(self, stop_event: Optional[threading.Event]):
        """stop_event 已设置时抛 StopTaskError，用于 click 前的最后一道检查。"""
        if stop_event is not None and stop_event.is_set():
            raise StopTaskError("用户请求停止任务")

    def _click_target(
        self, target_coords: list, mode: int = 0, wait_time: float = None, stop_event: Optional[threading.Event] = None
    ):
        """点击目标位置，让英雄移动过去（右键/A+左键/M+左键）"""
        key_time = self.war3_cfg["key_time"]
        # 移动指令（右键/A/M）都是英雄指令，英雄未选中时静默无效
        self.ensure_hero_selected(stop_event)
        self.dm.move_to(*target_coords)
        # 移动光标后的等待可中断：stop_event 触发时 interruptible_wait 抛 StopTaskError，
        # 避免发出多余的移动指令（上层会转去走最后一个路线点）。
        self.interruptible_wait(key_time, stop_event)
        self._check_stop(stop_event)
        if mode == 0:
            self.dm.right_click()
        elif mode == 1:
            self.dm.key_press_char("A")
            self.interruptible_wait(key_time, stop_event)
            self._check_stop(stop_event)
            # 确认点击标脏：A 键丢失时游戏未进 targeting，这一击是普通模式点击
            self.left_click()
        elif mode == 2:
            self.dm.key_press_char("M")
            self.interruptible_wait(key_time, stop_event)
            self._check_stop(stop_event)
            self.left_click()
        self.interruptible_wait(wait_time or self.war3_cfg["general_time"], stop_event)

    def move_to_point(
        self, target_coords: list, mode: int = 0, wait_time: float = None, stop_event: Optional[threading.Event] = None
    ):
        """
        移动到目标点（当前屏幕可见范围内）
        :param target_coords: 目标坐标（相对客户区）
        :param mode: 0右键移动、1 A+左键攻击移动、2 M+左键移动
        :param wait_time: 移动后等待时间
        :param stop_event: 事件设置时中断等待
        """
        self._click_target(target_coords, mode, wait_time, stop_event)

    def move_to_minimap_point(
        self,
        mini_coords,
        target_coords,
        mode: int = 0,
        wait_time: float = None,
        stop_event: Optional[threading.Event] = None,
    ):
        """
        通过小地图切换到目标位置所在窗口，然后点击目标位置让英雄走过去。
        :param mini_coords: 小地图上的坐标（用于切换视角），为空则跳过小地图点击
        :param target_coords: 切换视角后，主屏幕上的目标位置坐标，为空则只等待
        :param mode: 0右键移动、1 A+左键攻击移动、2 M+左键移动
        :param wait_time: 移动后等待时间
        :param stop_event: 事件设置时中断等待
        """
        # 必须在切视角之前确保选中：英雄已选中时按 F1 会把镜头居中回英雄，
        # 若在小地图点击之后按，刚切过去的视角被拉回、后续屏幕坐标点击全部错位。
        self.ensure_hero_selected(stop_event)
        # 小地图坐标为空时不点击小地图
        if mini_coords:
            self.dm.move_to(*mini_coords)
            # 切视角前的每段等待可中断，消除完成事件触发后仍要等满
            # key_time + general_time 的死区（合计约 0.6s）。
            self.interruptible_wait(self.war3_cfg["key_time"], stop_event)
            self._check_stop(stop_event)
            self.dm.left_click()
            self.interruptible_wait(self.war3_cfg["general_time"], stop_event)
        # 目标坐标为空时只等待，否则点击目标
        if target_coords:
            self._click_target(target_coords, mode, wait_time, stop_event)
        else:
            self.interruptible_wait(wait_time or self.war3_cfg["general_time"], stop_event)

    def go_through_teleport(self, tp: dict, stop_event: Optional[threading.Event] = None):
        """走到传送点并触发传送。

        :param tp: 传送点配置（mini_coords / coords / walk_mode / time / trigger / desc）
            trigger="walk"：踩圈即传，英雄走到即完成；
            trigger="click"：走近后右键该物体进入。
        :param stop_event: 事件设置时中断等待
        """
        logger.info(f"前往传送点：{tp.get('desc', '')}，等待时间：{tp.get('time', 3)}s")
        is_click = tp.get("trigger") == "click"
        move_mini_coords = tp.get("approach_mini_coords") if is_click else None
        move_coords = tp.get("approach_coords") if is_click else None
        self.move_to_minimap_point(
            move_mini_coords or tp.get("mini_coords"),
            move_coords or tp.get("coords"),
            tp.get("walk_mode", 1),
            tp.get("time", 3),
            stop_event,
        )
        if is_click:
            coords = tp.get("coords")
            if not coords:
                return
            # 右键点物体是英雄交互指令；前面移动 confirm 点击已标脏，这里必须重新确保选中。
            # 单击 F1 只选中不居中（双击才居中，ensure 有最小间隔防双击），不影响屏幕坐标。
            self.ensure_hero_selected(stop_event)
            self.dm.move_to(*coords)
            self.interruptible_wait(self.war3_cfg["key_time"], stop_event)
            self.dm.right_click()
            self.interruptible_wait(self.war3_cfg["general_time"], stop_event)

    def walk_points(self, points, stop_event: Optional[threading.Event] = None):
        """按顺序执行已解析的路线点（实体注册表 RoutePoint 序列）。

        walk 点 → move_to_minimap_point；teleport 点 → go_through_teleport。
        字段完整性由注册表构建时保证，这里直接取字段、不补默认值；
        不自行绑定窗口——须在调用方已有的 bind_window 上下文内调用；
        英雄选中由底层原语（_click_target/use_inventory_item）收口保证，无需调用方关心。

        :param points: RoutePoint 序列（kind 为 "walk" / "teleport"，data 为点字段）
        :param stop_event: 事件设置时中断等待
        """
        for p in points:
            if p.kind == "teleport":
                self.go_through_teleport(p.data, stop_event)
            else:
                d = p.data
                self.move_to_minimap_point(d["mini_coords"], d["coords"], d["walk_mode"], d["time"], stop_event)

    def use_inventory_item(self, hotkey: str, stop_event: Optional[threading.Event] = None):
        """使用背包物品（按快捷键）

        :param hotkey: 快捷键字符
        :param stop_event: 停止事件，设置时中断等待
        """
        # 物品快捷键只在英雄选中时生效
        self.ensure_hero_selected(stop_event)
        self.dm.key_press_char(hotkey)
        self.interruptible_wait(self.war3_cfg["key_time"], stop_event)

    def box_selection(self, coords, duration_time: float = 3.0):
        """
        框选区域，用于测试
        :param coords: [x1, y1, x2, y2]
        :param duration_time: 持续时间
        :return:
        """
        general_time = self.war3_cfg["general_time"]
        self.dm.move_to(*coords[:2])
        time.sleep(general_time)
        self.dm.left_down()
        time.sleep(general_time)
        self.dm.move_to(*coords[2:])
        time.sleep(duration_time)
        self.dm.left_up()
        # 框选会改变当前选中目标，英雄选中记账失效
        self.mark_hero_selection_dirty()
