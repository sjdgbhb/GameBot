"""规划领域模型与能力注册表单元测试。"""

import ast
import inspect

import pytest

from GameBot.runner.business.war3.jiubing2.entity_registry import EntityRegistry
from GameBot.runner.planning import abilities as abilities_module
from GameBot.runner.planning import model as model_module
from GameBot.runner.planning.abilities import AbilityRegistry, AbilityRegistryError
from GameBot.runner.planning.model import (
    RESULT_SUCCESS,
    RESULT_UNCERTAIN,
    SOURCE_MEASURED,
    SOURCE_USER,
    ExecutionResult,
    Observation,
    RuntimeState,
    StateStore,
    apply_execution_result,
)

pytestmark = [pytest.mark.unit]


def _cfg():
    return {
        "war3": {
            "jiubing2": {
                "items": [{"id": 7, "key": "fishing_rod", "name": "鱼竿", "cd": 3}],
                "layers": {"ingame": {"name": "局内"}},
                "scenes": {
                    "forest_city": {
                        "name": "森之城",
                        "layer": "ingame",
                        "anchors": {"fishing_spot": {"name": "鱼点", "tags": ["fishing_spot"], "coords": [945, 462]}},
                    }
                },
            }
        }
    }


def _planning_cfg():
    return {
        "capabilities": {
            "fishing_cast_once": {
                "kind": "atomic",
                "requires": {
                    "position": {"any_of": ["forest_city.fishing_spot"]},
                    "items": {"fishing_rod": 1},
                },
                "effects": {"progress": {"key": "fishing.cast", "amount": 1}},
                "cost": {"time": 8},
                "risk": "normal",
            }
        }
    }


def test_planning_model_is_pure_data_module():
    tree = ast.parse(inspect.getsource(model_module))
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    forbidden = {"pywin32", "win32com", "GameBot.runner.driver"}
    assert not any(any(name == item or name.startswith(item + ".") for item in forbidden) for name in imports)


def test_state_sources_progress_inventory_cooldown_and_user_input():
    state = RuntimeState.for_instance("玩家甲", "实例1")
    state.set_position("forest_city.fishing_spot", source=SOURCE_USER, confidence=0.9)
    state.set_inventory("fishing_rod", 1, source=SOURCE_MEASURED)
    state.set_cooldown("fishing_rod", 20.0, source=SOURCE_MEASURED)
    state.set_progress("fishing.cast", 3, source=SOURCE_USER)

    assert state.position.source == SOURCE_USER
    assert state.inventory_count("fishing_rod") == 1
    assert state.cooldown_remaining("fishing_rod", now=10.0) == 10.0
    assert state.progress_value("fishing.cast") == 3


def test_state_store_isolates_multi_instance_namespaces():
    store = StateStore()
    first = store.for_instance("玩家甲", "实例1")
    second = store.for_instance("玩家甲", "实例2")
    first.set_progress("fishing.cast", 7)
    second.set_position("forest_city.fishing_spot")

    assert first.namespace == "玩家甲:实例1"
    assert second.namespace == "玩家甲:实例2"
    assert second.progress_value("fishing.cast") == 0
    assert first.position.value is None


def test_apply_execution_result_success_and_uncertain_degrades_position():
    state = RuntimeState.for_instance("玩家甲", "实例1")
    state.set_position("forest_city.fishing_spot", confidence=1.0)
    apply_execution_result(
        state,
        ExecutionResult(RESULT_SUCCESS, (Observation("progress", "fishing.cast", 1),)),
        "fishing_cast_once",
    )
    assert state.progress_value("fishing.cast") == 1

    before = state.position.confidence
    apply_execution_result(state, ExecutionResult(RESULT_UNCERTAIN), "fishing_cast_once")
    assert state.position.confidence < before


def test_ability_registry_accepts_valid_capability_with_entity_references():
    registry = AbilityRegistry.from_config(_planning_cfg(), EntityRegistry(_cfg()))
    ability = registry.get("fishing_cast_once")
    assert ability.kind == "atomic"
    assert ability.progress_effect("fishing.cast") == 1


def test_ability_registry_accepts_and_rejects_position_tags():
    raw = _planning_cfg()["capabilities"]
    raw["fishing_cast_once"]["requires"]["position"] = {"any_tag": "fishing_spot"}
    registry = AbilityRegistry.from_config({"capabilities": raw}, EntityRegistry(_cfg()))
    assert registry.get("fishing_cast_once").requires["position"]["any_tag"] == "fishing_spot"

    raw = _planning_cfg()["capabilities"]
    raw["fishing_cast_once"]["requires"]["position"] = {"any_tag": "missing_tag"}
    with pytest.raises(AbilityRegistryError, match="位置标签"):
        AbilityRegistry.from_config({"capabilities": raw}, EntityRegistry(_cfg()))


@pytest.mark.parametrize(
    "mutate, fragment",
    [
        (lambda raw: raw["fishing_cast_once"].pop("requires"), "缺少非空 requires"),
        (lambda raw: raw["fishing_cast_once"].update({"kind": "bad"}), "kind"),
        (lambda raw: raw["fishing_cast_once"]["requires"]["items"].update({"missing_item": 1}), "不存在的物品"),
        (
            lambda raw: raw["fishing_cast_once"]["requires"].update({"position": {"at": "forest_city.missing"}}),
            "不存在的位置",
        ),
    ],
)
def test_ability_registry_rejects_invalid_contracts(mutate, fragment):
    raw = _planning_cfg()["capabilities"]
    mutate(raw)
    with pytest.raises(AbilityRegistryError, match=fragment):
        AbilityRegistry.from_config({"capabilities": raw}, EntityRegistry(_cfg()))


def test_ability_interface_does_not_own_window_lifecycle():
    source = inspect.getsource(abilities_module)
    assert "create_dm_client" not in source
    assert "prepare_game_window" not in source
    assert "bind_window" not in source
    assert "run_with_float_window" not in source
