"""SceneNavigator 自动寻路单元测试 — 任务只给目的地，导航器统一寻路、绑定并执行。"""

import sys
from unittest.mock import MagicMock

import pytest

for _mod in ("win32com", "win32com.client", "pythoncom", "winreg", "win32gui", "win32con", "win32api"):
    if _mod not in sys.modules:
        sys.modules[_mod] = MagicMock()

from GameBot.runner.business.war3.jiubing2.entity_registry import EntityRegistryError  # noqa: E402
from GameBot.runner.business.war3.jiubing2.scene_navigator import SceneNavigator  # noqa: E402
from tests.common.items import with_items  # noqa: E402

pytestmark = [pytest.mark.unit]

_SCENES = {
    "forest_city": {
        "name": "森之城",
        "layer": "ingame",
        "anchors": {
            "fishing_spot": {"name": "鱼点", "mini_coords": [138, 961], "coords": [945, 462]},
            "menethil_waygate": {"name": "森之城传送圈", "mini_coords": [260, 993], "coords": [1326, 280]},
        },
        "edges": {
            "teleport": {"menethil_waygate": {"trigger": "walk", "walk_mode": 2, "time": 2}},
            "routes": {
                "fishing_spot": {
                    "from": "forest_city.menethil_waygate",
                    "to": "forest_city.fishing_spot",
                    "time": 15,
                    "walk_mode": 2,
                }
            },
        },
    },
    "menethil": {
        "name": "米奈希尔",
        "layer": "ingame",
        "anchors": {
            "resurrection_stone": {"name": "米奈希尔复活石"},
            "forest_entrance": {"name": "远古森林外围入口"},
            "forest_waygate": {"name": "远古森林外围入口（传送圈）", "mini_coords": [161, 931], "coords": [790, 532]},
            "palace_waygate": {"name": "皇宫入口（传送圈）", "mini_coords": [287, 928], "coords": [1711, 433]},
        },
        "edges": {
            "teleport": {
                "forest_waygate": {"trigger": "walk", "walk_mode": 2, "time": 2, "to": "forest_city.menethil_waygate"},
                "palace_waygate": {"trigger": "walk", "walk_mode": 2, "time": 2, "to": "palace.menethil_waygate"},
            },
            "routes": {
                "forest_waygate": {
                    "from": "menethil.forest_entrance",
                    "to": "menethil.forest_waygate",
                    "time": 2,
                    "walk_mode": 2,
                },
                "palace_waygate": {
                    "from": "menethil.resurrection_stone",
                    "to": "menethil.palace_waygate",
                    "time": 7,
                    "walk_mode": 2,
                },
            },
        },
    },
    "palace": {
        "name": "皇宫",
        "layer": "ingame",
        "anchors": {"menethil_waygate": {"name": "米奈希尔传送圈"}},
        "edges": {"teleport": {}, "routes": {}},
    },
}


def _cfg():
    cfg = with_items()
    cfg["war3"]["jiubing2"].update(
        layers={"kk_room": {"name": "KK房间"}, "ingame": {"name": "局内"}},
        scenes=_SCENES,
        game={"travel_item_fast_use": {"panel_grid": [2, 4], "confirm_key": "z", "fast_teleport_time": 0.01}},
    )
    return cfg


def _hero(inventory=None):
    if inventory is None:
        inventory = [{"slot": 5, "item_id": 5}]
    return {"inventory": inventory, "inventory_slots": [{"slot": 5, "hotkey": "5"}]}


def _navigator(hero=None):
    cfg = _cfg()
    war3_cfg = {"general_time": 0.1}
    nav = SceneNavigator(MagicMock(), war3_cfg, _hero() if hero is None else hero, cfg, MagicMock(), MagicMock())
    order = MagicMock()
    nav.dm = order.dm
    nav._war3 = order.war3
    nav.use_travel_item = order.use_travel_item
    order.war3.prepare_game_window.return_value = 123
    return nav, order


def test_travel_to_binds_window_and_executes_path_in_order():
    nav, order = _navigator()
    stop = MagicMock()

    nav.travel_to("forest_city.fishing_spot", start="ingame.*", stop_event=stop, label="测试前往鱼点")

    names = [c[0] for c in order.mock_calls]
    assert (
        names.index("war3.prepare_game_window")
        < names.index("dm.bind_window")
        < names.index("dm.bind_window().__enter__")
        < names.index("use_travel_item")
        < names.index("war3.walk_points")
        < names.index("war3.interruptible_wait")
        < names.index("dm.bind_window().__exit__")
    )
    order.use_travel_item.assert_called_once_with("forest_entrance_scroll", stop)
    assert order.war3.walk_points.call_count == 2  # 米奈希尔传送圈路线 + 森之城鱼点路线
    order.war3.interruptible_wait.assert_called_once_with(2, stop)


def test_travel_to_empty_path_does_not_touch_window():
    nav, order = _navigator()

    nav.travel_to("forest_city.*", start="forest_city.menethil_waygate")

    order.war3.prepare_game_window.assert_not_called()
    order.dm.bind_window.assert_not_called()
    order.use_travel_item.assert_not_called()


def test_travel_to_no_usable_item_fails_before_binding():
    nav, order = _navigator(hero=_hero(inventory=[]))

    with pytest.raises(EntityRegistryError, match="可用旅行物品"):
        nav.travel_to("forest_city.*", start="ingame.*")

    order.war3.prepare_game_window.assert_not_called()
    order.dm.bind_window.assert_not_called()


def test_enter_palace_uses_navigation_path_inside_existing_binding():
    nav, order = _navigator(hero=_hero(inventory=[{"slot": 5, "item_id": 4}]))
    stop = MagicMock()

    nav.enter_palace(stop)

    order.war3.prepare_game_window.assert_not_called()
    order.dm.bind_window.assert_not_called()
    order.use_travel_item.assert_called_once_with("menethil_scroll", stop)
    order.war3.walk_points.assert_called_once()
    order.war3.interruptible_wait.assert_called_once_with(2, stop)


def test_use_travel_item_selects_hero_before_item_hotkey():
    """物品快捷键只在英雄选中时生效：按物品键前必须先经收口原语确保选中。"""
    cfg = _cfg()
    ui = MagicMock()
    ui.get_skill_coords.return_value = (100, 200)
    nav = SceneNavigator(
        MagicMock(),
        {"general_time": 0.01, "key_time": 0.01, "small_window_response_time": 0.01},
        _hero(),
        cfg,
        MagicMock(),
        ui,
    )
    order = MagicMock()
    nav.dm = order.dm
    nav._war3 = order.war3

    nav.use_travel_item("forest_entrance_scroll", MagicMock())

    names = [c[0] for c in order.mock_calls]
    assert "war3.ensure_hero_selected" in names
    assert names.index("war3.ensure_hero_selected") < names.index("dm.key_press_char")
    key_presses = [c.args[0] for c in nav.dm.key_press_char.call_args_list]
    assert key_presses == ["5", "z", "esc"]


def test_use_travel_item_fast_use_sequence():
    """快速使用法：物品键 → 点面板格（行2列4）→ 按确认键 z → 按还原键 esc，跳过施法延迟。"""
    cfg = _cfg()
    cfg["war3"]["jiubing2"]["game"] = {
        "travel_item_fast_use": {"panel_grid": [2, 4], "confirm_key": "z", "fast_teleport_time": 0.1}
    }
    ui = MagicMock()
    ui.get_skill_coords.return_value = (100, 200)
    nav = SceneNavigator(
        MagicMock(),
        {"general_time": 0.01, "key_time": 0.01, "small_window_response_time": 0.01},
        _hero(),
        cfg,
        MagicMock(),
        ui,
    )
    order = MagicMock()
    nav.dm = order.dm
    nav._war3 = order.war3

    nav.use_travel_item("forest_entrance_scroll", MagicMock())

    ui.get_skill_coords.assert_called_once_with(2, 4)
    key_presses = [c.args[0] for c in nav.dm.key_press_char.call_args_list]
    assert key_presses == ["5", "z", "esc"]
    names = [c[0] for c in order.mock_calls]
    # 面板点击必须在两次按键之间，且走标脏原语
    assert names.index("dm.key_press_char") < names.index("dm.move_to")
    assert "war3.left_click" in names
    # 物品键后鼠标立即定位面板格（技能面板随选中恒在，无面板出现等待）
    first_key = names.index("dm.key_press_char")
    assert names[first_key + 1] == "dm.move_to" or names[first_key + 1] == "war3.interruptible_wait"
