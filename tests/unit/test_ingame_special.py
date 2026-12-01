"""局内特殊任务鱼点路线单元测试 — 构造时取路线，不可用即报错（早于声望/大漠客户端）。"""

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
            "fishing_spot": {"from": "forest_city.diana", "to": "forest_city.fishing_spot", "time": 15, "walk_mode": 2}
        },
    },
}

# 解析后的缺省走点：取 fishing_spot 锚点接近数据 + 路线级 walk_mode/time
_FISHING_POINT = {"mini_coords": [138, 961], "coords": [945, 462], "walk_mode": 2, "time": 15}


def _cfg(scenes):
    cfg = with_items()
    cfg["war3"]["jiubing2"].update(
        layers={"kk_room": {"name": "KK房间"}, "ingame": {"name": "局内"}}, scenes=scenes, tasks={}
    )
    return cfg


@patch.object(ingame_special, "DailyReputationTask")
def test_route_loaded_in_init(mock_daily):
    task = ingame_special.IngameSpecialTask(_cfg({"forest_city": _FOREST_CITY}))
    assert task.fishing_route.ref == "forest_city.fishing_spot"
    assert [p.data for p in task.fishing_route.points] == [_FISHING_POINT]
    assert task._fishing_route_dest == "森之城.鱼点"


@patch.object(ingame_special, "DailyReputationTask")
def test_route_out_of_closure_fails_before_reputation(mock_daily):
    with pytest.raises(SceneUnavailableError, match="war3.jiubing2.scenes.forest_city"):
        ingame_special.IngameSpecialTask(_cfg({}))
    mock_daily.assert_not_called()


@patch.object(ingame_special, "DailyReputationTask")
def test_route_missing_fails_before_reputation(mock_daily):
    scene_only = {
        "forest_city": {k: v for k, v in _FOREST_CITY.items() if k != "edges"}
        | {"edges": {"teleport": _FOREST_CITY["edges"]["teleport"]}}
    }
    with pytest.raises(EntityRegistryError, match="未知路线"):
        ingame_special.IngameSpecialTask(_cfg(scene_only))
    mock_daily.assert_not_called()


@patch.object(ingame_special, "resolve_bind_cfg", return_value={})
@patch.object(ingame_special, "DailyReputationTask")
def test_walk_inside_bind_context(mock_daily, _mock_bind):
    """prepare_game_window → bind_window → walk_points（在绑定上下文内执行路线）。"""
    task = ingame_special.IngameSpecialTask(_cfg({"forest_city": _FOREST_CITY}))
    order = MagicMock()
    task.war3 = order.war3
    task.dm = order.dm
    task.war3.prepare_game_window.return_value = 123
    stop = MagicMock()
    task._walk_to_fishing_spot(stop)
    names = [c[0] for c in order.mock_calls]
    assert (
        names.index("war3.prepare_game_window")
        < names.index("dm.bind_window")
        < names.index("dm.bind_window().__enter__")
        < names.index("war3.walk_points")
        < names.index("dm.bind_window().__exit__")
    )
    task.war3.walk_points.assert_called_once_with(task.fishing_route.points, stop)
