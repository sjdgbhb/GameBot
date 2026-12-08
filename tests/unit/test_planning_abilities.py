"""钓鱼/移动/物品能力适配器单元测试。"""

import inspect
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from GameBot.config import config
from GameBot.runner.business.war3.jiubing2 import ItemTable
from GameBot.runner.planning.jiubing2.abilities import FishingCastOnceAbility, MovementAbility, UseItemAbility
from GameBot.runner.planning.jiubing2.abilities import fishing as fishing_module
from GameBot.runner.planning.jiubing2.abilities import items as items_module
from GameBot.runner.planning.jiubing2.abilities import movement as movement_module
from GameBot.runner.planning.model import RESULT_FAILURE, RESULT_SUCCESS, RESULT_UNCERTAIN, PlanStep, RuntimeState

pytestmark = [pytest.mark.unit]


def _fishing_task(retracted=True, fishing_cfg=None):
    task = MagicMock()
    task._next_cast_at = 0.0
    task.fishing_cfg = fishing_cfg or {}
    task._ocr_bbox = None
    task.dm = MagicMock()
    task._wait_and_retract.return_value = retracted
    return task


def test_fishing_cast_once_success_returns_progress_observation():
    task = _fishing_task(retracted=True)
    result = FishingCastOnceAbility(task).execute()
    assert result.status == RESULT_SUCCESS
    assert any(obs.type == "progress" and obs.key == "fishing.cast" and obs.value == 1 for obs in result.observations)
    task._cast_rod.assert_called_once_with()
    task._wait_and_retract.assert_called_once_with()


def test_fishing_cast_once_no_retract_is_failure():
    result = FishingCastOnceAbility(_fishing_task(retracted=False)).execute()
    assert result.status == RESULT_FAILURE
    assert any(obs.type == "failure" for obs in result.observations)


def test_fishing_cast_once_exception_is_uncertain():
    task = _fishing_task(retracted=True)
    task._cast_rod.side_effect = RuntimeError("输入失败")
    result = FishingCastOnceAbility(task).execute()
    assert result.status == RESULT_UNCERTAIN
    assert "输入失败" in result.message


def test_fishing_cast_once_ocr_text_is_additional_observation():
    ocr = MagicMock()
    ocr.ocr_from_array.return_value = "钓鱼成功"
    task = _fishing_task(retracted=True)
    task._ocr_bbox = (0, 0, 10, 10)
    result = FishingCastOnceAbility(task, ocr_client=ocr).execute()
    assert result.status == RESULT_SUCCESS
    assert any(obs.type == "text" and obs.value == "钓鱼成功" for obs in result.observations)


def test_movement_executes_route_in_current_binding_without_window_lifecycle():
    registry = MagicMock()
    route = SimpleNamespace(points=[SimpleNamespace(kind="walk", data={})])
    registry.route.return_value = route
    war3 = MagicMock()
    step = PlanStep(
        index=1,
        kind="move_edge",
        capability="move_edge:r1",
        params={"edge_kind": "route", "edge_ref": "r1", "to": "forest_city.fishing_spot"},
    )

    result = MovementAbility(war3, registry).execute(step)

    assert result.status == RESULT_SUCCESS
    war3.walk_points.assert_called_once_with(route.points, None)
    assert not war3.prepare_game_window.called
    assert not war3.bind_window.called
    assert "dm" not in inspect.signature(MovementAbility.__init__).parameters


def test_use_item_executes_after_inventory_and_cooldown_pass():
    table = ItemTable.from_cfg(config.load_task("war3.jiubing2"))
    item_id = table.item("forest_entrance_scroll").id
    hero = {
        "inventory": [{"slot": 0, "item_id": item_id}],
        "inventory_slots": [{"slot": 0, "hotkey": "1"}],
    }
    state = RuntimeState.for_instance("玩家甲", "实例1")
    state.set_inventory("forest_entrance_scroll", 1)
    navigator = MagicMock()
    step = PlanStep(
        index=1,
        kind="use_item",
        capability="use_item:forest_entrance_scroll",
        params={"edge_ref": "forest_entrance_scroll", "to": "menethil.forest_entrance"},
    )

    result = UseItemAbility(navigator, hero, table).execute(step, state)

    assert result.status == RESULT_SUCCESS
    navigator.use_travel_item.assert_called_once_with("forest_entrance_scroll", None)
    assert any(obs.type == "cooldown" and obs.key == "teleport_scroll" for obs in result.observations)


def test_use_item_missing_or_cooling_does_not_execute():
    table = ItemTable.from_cfg(config.load_task("war3.jiubing2"))
    item_id = table.item("forest_entrance_scroll").id
    hero = {
        "inventory": [{"slot": 0, "item_id": item_id}],
        "inventory_slots": [{"slot": 0, "hotkey": "1"}],
    }
    ability = UseItemAbility(MagicMock(), hero, table)
    step = PlanStep(
        index=1,
        kind="use_item",
        capability="use_item:forest_entrance_scroll",
        params={"edge_ref": "forest_entrance_scroll"},
    )

    missing_state = RuntimeState.for_instance("玩家甲", "实例1")
    missing_result = ability.execute(step, missing_state)
    assert missing_result.status == RESULT_FAILURE
    assert not ability.navigator.use_travel_item.called

    cooling_state = RuntimeState.for_instance("玩家甲", "实例1")
    cooling_state.set_inventory("forest_entrance_scroll", 1)
    cooling_state.set_cooldown("teleport_scroll", time.time() + 30)
    cooling_result = ability.execute(step, cooling_state)
    assert cooling_result.status == RESULT_FAILURE
    assert "cooldown:forest_entrance_scroll" in cooling_result.message
    assert not ability.navigator.use_travel_item.called


def test_game_ability_modules_do_not_manage_window_lifecycle():
    for module in (fishing_module, movement_module, items_module):
        source = inspect.getsource(module)
        assert "create_dm_client" not in source
        assert "prepare_game_window" not in source
        assert "bind_window" not in source
        assert "run_with_float_window" not in source
