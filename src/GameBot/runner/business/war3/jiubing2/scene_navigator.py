"""
场景导航 — 通过传送+小地图+坐标将英雄从 A 场景移动到 B 场景。
endless_cfg 作为方法参数传入，不持久化到实例。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    import threading

    from GameBot.runner.driver.base import DmClientBase as DmClient
from GameBot.config import resolve_bind_cfg
from GameBot.utils import logger

from .combat_helper import get_inventory_hotkey, inventory_travel_item_keys
from .entity_registry import EntityRegistry, ItemTable, scene_anchor_view


class SceneNavigator:
    """九种兵器2 游戏内场景切换。

    负责英雄在不同地图场景之间的移动：米奈希尔 ↔ 皇宫 ↔ 无尽地图。
    依赖 _war3（War3Business）提供 move_to_minimap_point / center_hero 等移动原语，
    依赖 _ui（GameUI）提供 get_skill_coords 用于点击 NPC 技能格。
    """

    def __init__(self, dm: DmClient, war3_cfg: dict, hero_cfg: dict, cfg: dict, war3, game_ui):
        """
        :param dm: DmClient
        :param war3_cfg: war3 配置（窗口尺寸、响应时间等）
        :param hero_cfg: 英雄配置（背包物品）
        :param cfg: 任务依赖闭包配置（load_task 结果，需含 game 段与
            scenes.menethil / scenes.palace 命名空间配置）
        :param war3: War3Business 实例
        :param game_ui: GameUI 实例
        """
        self.dm = dm
        self.war3_cfg = war3_cfg
        self.hero_cfg = hero_cfg
        self._cfg = cfg
        self.game_cfg = cfg.get("war3", {}).get("jiubing2", {}).get("game", {})
        scenes = cfg.get("war3", {}).get("jiubing2", {}).get("scenes", {})
        self.menethil_cfg = scenes.get("menethil", {})
        self.palace_cfg = scenes.get("palace", {})
        self._war3 = war3
        self._ui = game_ui
        self.items = ItemTable.from_cfg(cfg)
        self._menethil_scroll_id = self.items.item_id("menethil_scroll")

    def enter_palace(self, stop_event: Optional["threading.Event"] = None):
        """按导航图自动寻路进入皇宫（调用方须已绑定 war3 窗口）。

        当前拓扑下通常推导为：米奈希尔传送卷 → 复活石到皇宫入口路线 → 踩皇宫传送圈。
        """
        logger.info("进入皇宫")
        self.travel_to_in_current_binding(
            "palace.menethil_waygate",
            start="ingame.*",
            stop_event=stop_event,
            label="进入皇宫",
        )

    def use_travel_item(self, item_ref: str, stop_event: Optional["threading.Event"] = None):
        """使用背包中的旅行物品（通常为传送卷轴），快速法取消施法延迟并等待落点转场。"""
        item = self.items.item(item_ref)
        hotkey = get_inventory_hotkey(self.hero_cfg, item.id)
        if not hotkey:
            raise RuntimeError(f"英雄物品栏未配置旅行物品「{item.name}」（{item.key}）")
        logger.info(f"使用旅行物品：{item.name}")
        # 物品快捷键只在英雄选中时生效：经输入层收口原语确保选中，
        # 否则英雄未选中（如开局直接启动任务）时物品键静默无效。
        self._war3.ensure_hero_selected(stop_event)
        self.dm.key_press_char(hotkey)
        # 快速使用法（game.travel_item_fast_use）：物品键按下即进入传送施法（带延迟），
        # 与英雄技能面板无关；点击面板格 → 按确认键是取消施法延迟的技巧，
        # 约 1 秒传送完毕。确认键后须按还原键，否则英雄技能面板回不到最初面板。
        fast = self.game_cfg["travel_item_fast_use"]
        grid = fast["panel_grid"]
        swt = self.war3_cfg["small_window_response_time"]
        sx, sy = self._ui.get_skill_coords(grid[0], grid[1])
        self.dm.move_to(sx, sy)
        self._war3.interruptible_wait(fast.get("pre_click_time", self.war3_cfg["key_time"]), stop_event)
        self._war3.left_click()
        # 点击后出现新面板，留小窗响应时间再按确认键
        self._war3.interruptible_wait(swt, stop_event)
        self.dm.key_press_char(fast.get("confirm_key", "z"))
        self._war3.interruptible_wait(fast.get("pre_reset_time", self.war3_cfg["key_time"]), stop_event)
        self.dm.key_press_char(fast.get("reset_key", "esc"))
        self._war3.interruptible_wait(fast.get("fast_teleport_time", 1), stop_event)

    def _plan_travel(self, destination: str, start: str):
        """按当前背包旅行物品搜索导航路径，返回注册表与路径。"""
        registry = EntityRegistry.from_cfg(self._cfg)
        start_state = registry.parse_state(start)
        destination_state = registry.parse_state(destination)
        allowed_items = inventory_travel_item_keys(self.hero_cfg, self.items)
        return registry, registry.find_path(start_state, destination_state, allowed_items=allowed_items)

    def _resolve_travel(self, destination: str, start: str, label: Optional[str]):
        """搜索并记录导航路径，返回注册表、路径与展示标签。"""
        registry, path = self._plan_travel(destination, start)
        label = label or f"前往{registry.display(path.destination)}"
        if not path.edges:
            return registry, path, label

        edge_desc = []
        for edge in path.edges:
            if edge.kind == "item":
                edge_desc.append(f"物品:{edge.payload.name}")
            elif edge.kind == "route":
                edge_desc.append(f"路线:{edge.ref}")
            else:
                edge_desc.append(f"传送:{edge.ref}")
        logger.info(f"{label}：{' → '.join(edge_desc)}（预计 {path.time:g}s）")
        return registry, path, label

    def travel_to(
        self,
        destination: str,
        start: str = "ingame.*",
        stop_event: Optional["threading.Event"] = None,
        label: Optional[str] = None,
    ):
        """自动寻路并执行跨场景移动（自行准备并绑定 war3 窗口）。

        start/destination 使用实体注册表位置写法。任务只声明目的地；物品边、
        场景内路线边与传送边由 EntityRegistry 组成导航图并搜索最短路径。
        空路径（已到达目的地范围）不触碰窗口；已在绑定上下文中的调用方使用
        `travel_to_in_current_binding`，避免嵌套绑定。
        """
        registry, path, label = self._resolve_travel(destination, start, label)
        if not path.edges:
            logger.info(f"{label}：当前已在目的地范围内，跳过移动")
            return

        hwnd = self._war3.prepare_game_window()
        if not hwnd:
            raise RuntimeError(f"未找到 war3 窗口，{label}失败")
        with self.dm.bind_window(hwnd, bind_cfg=resolve_bind_cfg(self.war3_cfg)):
            self._execute_navigation_path(path, registry, stop_event, label)

    def travel_to_in_current_binding(
        self,
        destination: str,
        start: str = "ingame.*",
        stop_event: Optional["threading.Event"] = None,
        label: Optional[str] = None,
    ):
        """在当前已有 war3 绑定上下文中自动寻路并执行，不重新准备/绑定窗口。"""
        registry, path, label = self._resolve_travel(destination, start, label)
        if not path.edges:
            logger.info(f"{label}：当前已在目的地范围内，跳过移动")
            return
        self._execute_navigation_path(path, registry, stop_event, label)

    def _execute_navigation_path(self, path, registry: EntityRegistry, stop_event, label: str):
        """按搜索路径执行物品/路线/传送边（须在绑定上下文内调用）。"""
        for edge in path.edges:
            if edge.kind == "item":
                self.use_travel_item(edge.ref, stop_event)
            elif edge.kind == "route":
                route = edge.payload
                logger.info(f"{label}：执行路线 {route.ref} → {registry.display(route.to)}")
                self._war3.walk_points(route.points, stop_event)
            elif edge.kind == "teleport":
                point = registry.teleport_point(edge.ref)
                logger.info(f"{label}：触发传送 {edge.ref}（{point.get('desc', '')}）")
                if point.get("trigger") == "walk":
                    self._war3.interruptible_wait(point.get("time", 3), stop_event)
                else:
                    self._war3.go_through_teleport(point, stop_event)
            else:
                raise RuntimeError(f"{label}包含未知导航边类型 {edge.kind!r}")

    # 中文路线名 → menethil.yaml 中 anchors.resurrection_stone.skills 英文键名映射
    ROUTE_SCHEME_TO_SKILL_KEY = {
        "奇异之地": "strange_land",
        "荒漠废墟": "unknown_cave",
    }

    def tp_to_patrol_area(self, route_scheme: str, stop_event: Optional["threading.Event"] = None):
        """TP 至米奈希尔 → 走到复活石 NPC → 点击传送至对应区域。

        :param route_scheme: 路线方案名称（中文，如 "奇异之地" 或 "荒漠废墟"，
            通过 ROUTE_SCHEME_TO_SKILL_KEY 映射到 menethil.yaml 中的英文技能键）
        :param stop_event: 停止事件
        """
        logger.info(f"传送至巡逻区域：{route_scheme}")
        # 1. 使用米奈希尔传送卷轴（key=menethil_scroll）传送至米奈希尔，
        #    统一走 use_travel_item（含快速使用法与居中）
        self.use_travel_item("menethil_scroll", stop_event)
        gt = self.war3_cfg["general_time"]

        # 2. 走到复活石 NPC 并点击（位置在 anchors.resurrection_stone，走法在同键 edges.walk）
        stone_cfg = scene_anchor_view(self.menethil_cfg, "resurrection_stone")
        coords = stone_cfg.get("coords", [0, 0])
        self._war3.move_to_minimap_point(
            stone_cfg.get("mini_coords"),
            [coords[0] - 100, coords[1]],
            stone_cfg.get("walk_mode", 2),
            stone_cfg.get("time", 5),
            stop_event,
        )
        self.dm.move_to(*coords)
        self._war3.interruptible_wait(gt, stop_event)
        self._war3.left_click()
        self._war3.interruptible_wait(self.war3_cfg["small_window_response_time"], stop_event)

        # 3. 点击对应技能格传送（技能格由 menethil.yaml 中 anchors.resurrection_stone.skills 映射配置）
        skills = stone_cfg.get("skills", {})
        skill_key = self.ROUTE_SCHEME_TO_SKILL_KEY.get(route_scheme, route_scheme)
        grid = (skills.get(skill_key) or {}).get("grid")
        if not grid:
            logger.error(f"复活石技能格映射中未找到路线方案「{route_scheme}」（技能键「{skill_key}」）")
            return
        target_coords = self._ui.get_skill_coords(*grid)
        self.dm.move_to(*target_coords)
        self._war3.interruptible_wait(gt, stop_event)
        self._war3.left_click()
        self._war3.interruptible_wait(gt, stop_event)
        logger.info(f"已传送至{route_scheme}")

    def enter_endless(self, task, endless_cfg: dict, stop_event: Optional["threading.Event"] = None):
        """从皇宫走到无尽 NPC → 重置层数 → 进入无尽地图。

        流程：小地图走到 NPC 附近 → 点击 NPC →
        点击重置技能格 → 点击进入技能格。

        重置类型由 min_level 自动判断：< 15 重置为 1 层，>= 15 重置为 15 层。

        :param task: 任务对象（需有 game_start_time 属性，用于计算重置 cd）
        :param endless_cfg: 无尽配置（min_level / wait_time）
        :param stop_event: 停止事件，设置时中断等待
        """
        logger.info("进入无尽")
        gt = self.war3_cfg["general_time"]

        npc = scene_anchor_view(self.palace_cfg, "endless_npc")
        coords = npc["coords"]
        self._war3.move_to_minimap_point(
            npc["mini_coords"],
            [coords[0] - 100, coords[1]],
            npc["walk_mode"],
            npc["time"],
            stop_event,
        )
        self.dm.move_to(*coords)
        self._war3.interruptible_wait(gt, stop_event)
        self._war3.left_click()
        self._war3.interruptible_wait(self.war3_cfg["small_window_response_time"], stop_event)

        npc_skills = npc["skills"]

        # 重置无尽层数（受 cd 限制）：min_level < 15 重置为 1 层，>= 15 重置为 15 层
        min_level = endless_cfg.get("min_level", 1)
        reset_type = 1 if min_level < 15 else 15
        skill_key = f"reset_{reset_type}"
        reset_grid = (npc_skills.get(skill_key) or {}).get("grid")
        if reset_grid is None:
            logger.warning(f"未找到重置类型 {reset_type} 的 grid 配置（{skill_key}），跳过重置")
        else:
            reset_coords = self._ui.get_skill_coords(*reset_grid)
            wait_time = endless_cfg["wait_time"] - (time.time() - task.game_start_time)
            if wait_time > 0:
                logger.info(f"重置无尽层数为 {reset_type} 层，等待重置 cd，等待 {round(wait_time)}s")
                self._war3.interruptible_wait(wait_time, stop_event)
                self.dm.move_to(*reset_coords)
                self._war3.interruptible_wait(gt, stop_event)
                self._war3.left_click()
                self._war3.interruptible_wait(gt, stop_event)

        enter_coords = self._ui.get_skill_coords(*npc_skills["enter"]["grid"])
        self.dm.move_to(*enter_coords)
        self._war3.interruptible_wait(gt, stop_event)
        self._war3.left_click()
        self._war3.interruptible_wait(gt, stop_event)
