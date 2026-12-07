"""局内特殊任务钓鱼点自动导航单元测试 — 构造时预检路径，不可用即报错（早于声望/大漠客户端）。"""

import sys
from unittest.mock import MagicMock, patch

import pytest

# Mock win32com 等大漠依赖，使 3.12 环境能导入任务模块
for _mod in ("win32com", "win32com.client", "pythoncom", "winreg", "win32gui", "win32con", "win32api"):
    if _mod not in sys.modules:
        sys.modules[_mod] = MagicMock()

from GameBot.runner.business.war3.jiubing2.entity_registry import (  # noqa: E402
    EntityRegistryError,
    SceneUnavailableError,
)
from GameBot.runner.tasks.war3.jiubing2.festival import ingame_special  # noqa: E402
from tests.common.items import with_items  # noqa: E402

pytestmark = [pytest.mark.unit]

_TASK = "war3.jiubing2.tasks.festival.ingame_special"

_FOREST_CITY = {
    "name": "森之城",
    "layer": "ingame",
    "anchors": {
        "fishing_spot": {"name": "鱼点", "mini_coords": [138, 961], "coords": [945, 462]},
        "diana": {"name": "狄安娜", "mini_coords": [230, 986], "coords": [936, 432]},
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
}

_MENETHIL = {
    "name": "米奈希尔",
    "layer": "ingame",
    "anchors": {
        "resurrection_stone": {"name": "米奈希尔复活石"},
        "forest_entrance": {"name": "远古森林外围入口"},
        "forest_waygate": {"name": "远古森林外围入口（传送圈）", "mini_coords": [161, 931], "coords": [790, 532]},
    },
    "edges": {
        "teleport": {
            "forest_waygate": {"trigger": "walk", "walk_mode": 2, "time": 2, "to": "forest_city.menethil_waygate"}
        },
        "routes": {
            "forest_waygate": {
                "from": "menethil.forest_entrance",
                "to": "menethil.forest_waygate",
                "time": 2,
                "walk_mode": 2,
            }
        },
    },
}


def _cfg(scenes, inventory=None):
    cfg = with_items()
    if inventory is None:
        inventory = [{"slot": 4, "item_id": 5}]
    cfg["hero"] = {
        "inventory": inventory,
        "inventory_slots": [{"slot": 4, "hotkey": "5"}],
    }
    cfg["war3"]["jiubing2"].update(
        layers={"kk_room": {"name": "KK房间"}, "ingame": {"name": "局内"}},
        scenes=scenes,
        tasks={
            "festival": {
                "ingame_special": {
                    "name": "声望钓鱼",
                    "orchestration": {
                        "fishing": {
                            "enabled": True,
                            "selected": "forest_city",
                            "spots": [
                                {
                                    "key": "forest_city",
                                    "label": "森之城钓鱼点",
                                    "destination": "forest_city.fishing_spot",
                                }
                            ],
                        }
                    },
                }
            },
            "reputation": {"daily_reputation": {}},
            "others": {"fishing": {}},
        },
    )
    cfg["_extends"] = {_TASK: []}
    return cfg


def _valid_cfg():
    return _cfg({"forest_city": _FOREST_CITY, "menethil": _MENETHIL})


@patch.object(ingame_special, "DailyReputationTask")
def test_fishing_spot_loaded_in_init(mock_daily):
    task = ingame_special.IngameSpecialTask(_valid_cfg())
    assert task.fishing_spot["key"] == "forest_city"
    assert task.fishing_spot["destination"] == "forest_city.fishing_spot"
    assert task._fishing_route_dest == "森之城.鱼点"
    assert [(e.kind, e.ref) for e in task._fishing_path.edges] == [
        ("item", "forest_entrance_scroll"),
        ("route", "menethil.forest_waygate"),
        ("teleport", "menethil.forest_waygate"),
        ("route", "forest_city.fishing_spot"),
    ]
    mock_daily.assert_called_once()


@patch.object(ingame_special, "DailyReputationTask")
def test_destination_out_of_closure_fails_before_reputation(mock_daily):
    with pytest.raises(SceneUnavailableError, match="war3.jiubing2.scenes.forest_city"):
        ingame_special.IngameSpecialTask(_cfg({}))
    mock_daily.assert_not_called()


@patch.object(ingame_special, "DailyReputationTask")
def test_missing_route_fails_before_reputation(mock_daily):
    forest_scene = {k: v for k, v in _FOREST_CITY.items() if k != "edges"} | {
        "edges": {"teleport": _FOREST_CITY["edges"]["teleport"]}
    }
    with pytest.raises(EntityRegistryError, match=r"无法从 局内\.\* 导航到 森之城\.鱼点"):
        ingame_special.IngameSpecialTask(_cfg({"forest_city": forest_scene, "menethil": _MENETHIL}))
    mock_daily.assert_not_called()


@patch.object(ingame_special, "DailyReputationTask")
def test_missing_travel_item_fails_before_reputation(mock_daily):
    with pytest.raises(EntityRegistryError, match="可用旅行物品"):
        ingame_special.IngameSpecialTask(_cfg({"forest_city": _FOREST_CITY, "menethil": _MENETHIL}, inventory=[]))
    mock_daily.assert_not_called()


@patch.object(ingame_special, "DailyReputationTask")
def test_fishing_disabled_skips_travel_validation(mock_daily):
    cfg = _cfg({})
    view = cfg["war3"]["jiubing2"]["tasks"]["festival"]["ingame_special"]
    view["orchestration"]["fishing"]["enabled"] = False
    task = ingame_special.IngameSpecialTask(cfg)
    assert task.fishing_spot["key"] == "forest_city"
    mock_daily.assert_called_once()


@patch.object(ingame_special, "DailyReputationTask")
def test_travel_delegates_to_navigator(mock_daily):
    """任务层只传目的地与起点，窗口准备/绑定/路径执行都由 SceneNavigator 负责。"""
    task = ingame_special.IngameSpecialTask(_valid_cfg())
    task.nav = MagicMock()
    stop = MagicMock()
    task._travel_to_fishing_spot(stop)
    task.nav.travel_to.assert_called_once_with(
        "forest_city.fishing_spot",
        start="ingame.*",
        stop_event=stop,
        label="前往森之城钓鱼点",
    )
