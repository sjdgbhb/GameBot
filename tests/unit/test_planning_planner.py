"""确定性规划器单元测试。"""

import ast
import inspect
from dataclasses import replace

import pytest

from GameBot.config import TodoEntry
from GameBot.runner.business.war3.jiubing2.entity_registry import EntityRegistry
from GameBot.runner.planning import planner as planner_module
from GameBot.runner.planning.abilities import AbilityRegistry
from GameBot.runner.planning.explain import explain_plan
from GameBot.runner.planning.model import Goal, RuntimeState
from GameBot.runner.planning.planner import DeterministicPlanner, PlanningError
from GameBot.runner.planning.validator import validate_plan

pytestmark = [pytest.mark.unit]


def _registry():
    return EntityRegistry.load_all()


def _abilities(registry, positions=None):
    position_requires = {"any_tag": "fishing_spot"} if positions is None else {"any_of": positions}
    return AbilityRegistry.from_config(
        {
            "capabilities": {
                "fishing_cast_once": {
                    "kind": "atomic",
                    "requires": {
                        "position": position_requires,
                        "items": {"fishing_rod": 1},
                    },
                    "effects": {"progress": {"key": "fishing.cast", "amount": 1}},
                    "cost": {"time": 11},
                    "risk": "normal",
                }
            }
        },
        registry,
    )


def _state(position, *items):
    state = RuntimeState.for_instance("玩家甲", "实例1")
    state.set_position(position)
    for item in items:
        state.set_inventory(item, 1)
    return state


def test_planner_is_pure_offline_module():
    tree = ast.parse(inspect.getsource(planner_module))
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    assert not any(
        name == "pywin32" or name.startswith("win32com") or name.startswith("GameBot.runner.driver") for name in imports
    )


def test_count_goal_direct_walk_plan_contains_movement_and_50_casts():
    registry = _registry()
    abilities = _abilities(registry)
    state = _state("forest_city.diana", "fishing_rod", "forest_entrance_scroll")
    plan = DeterministicPlanner().plan(Goal("fishing.cast", "count", 50), registry, state, abilities)

    ability_steps = [step for step in plan.steps if step.kind == "ability"]
    assert len(ability_steps) == 50
    assert plan.steps[0].kind == "move_edge"
    assert plan.steps[0].params["edge_kind"] == "route"
    assert plan.steps[0].params["edge_ref"] == "forest_city.diana_to_fishing_spot"
    assert validate_plan(plan, abilities, registry).valid

    text = explain_plan(plan).render_text()
    assert "选择能力 fishing_cast_once" in text
    assert "forest_city.fishing_spot" in text


def test_scroll_route_and_teleport_circle_are_used_when_walking_is_impossible():
    registry = _registry()
    abilities = _abilities(registry, ["forest_city.fishing_spot"])
    state = _state("tavern.spawn", "fishing_rod", "forest_entrance_scroll")
    plan = DeterministicPlanner().plan(Goal("fishing.cast", "count", 2), registry, state, abilities)

    movement_kinds = [step.params["edge_kind"] for step in plan.steps if step.kind in ("move_edge", "use_item")]
    assert "item" in movement_kinds
    assert "route" in movement_kinds
    assert "teleport" in movement_kinds
    assert plan.steps[0].kind == "use_item"
    assert plan.steps[0].params["edge_ref"] == "forest_entrance_scroll"


def test_any_tag_discovers_all_fishing_spot_candidates():
    registry = _registry()
    abilities = _abilities(registry)
    state = _state("tavern.spawn", "fishing_rod", "forest_entrance_scroll", "menethil_scroll")

    plan = DeterministicPlanner().plan(Goal("fishing.cast", "count", 2), registry, state, abilities)

    comparison_positions = {
        item["position"] for item in plan.explanations[0]["comparisons"] if item["capability"] == "fishing_cast_once"
    }
    assert comparison_positions == {"forest_city.fishing_spot", "menethil.fishing_spot"}


def test_goal_spots_filter_positions_before_cost_selection():
    registry = _registry()
    abilities = _abilities(registry)
    state = _state("tavern.spawn", "fishing_rod", "forest_entrance_scroll", "menethil_scroll")
    goal = Goal("fishing.cast", "count", 2, params={"spots": ["forest_city.fishing_spot"]})

    plan = DeterministicPlanner().plan(goal, registry, state, abilities)

    item_refs = [step.params.get("edge_ref") for step in plan.steps if step.kind == "use_item"]
    assert "forest_entrance_scroll" in item_refs
    assert "menethil_scroll" not in item_refs


def test_goal_spots_without_intersection_is_explicitly_unsolvable():
    registry = _registry()
    abilities = _abilities(registry)
    state = _state("tavern.spawn", "fishing_rod", "forest_entrance_scroll")
    goal = Goal("fishing.cast", "count", 2, params={"spots": ["forest_city.diana"]})

    with pytest.raises(PlanningError) as exc:
        DeterministicPlanner().plan(goal, registry, state, abilities)
    assert "可用位置不包含能力" in str(exc.value.diagnostics[0].message)


def test_missing_travel_item_produces_diagnostic_instead_of_plan():
    registry = _registry()
    abilities = _abilities(registry)
    state = _state("tavern.spawn", "fishing_rod")
    with pytest.raises(PlanningError) as exc:
        DeterministicPlanner().plan(Goal("fishing.cast", "count", 50), registry, state, abilities)
    assert "无可行候选计划" in str(exc.value)
    assert any("无法补齐位置" in diagnostic.message for diagnostic in exc.value.diagnostics)


def test_todo_or_incomplete_facts_are_excluded_and_diagnosed():
    registry = _registry()
    edge = registry.navigation_edges[0]
    registry.navigation_edges = []
    registry.unavailable_navigation_edges = [{"edge": edge, "todos": [TodoEntry("test.time", ("time",))]}]
    abilities = _abilities(registry)
    state = _state("tavern.spawn", "fishing_rod", "forest_entrance_scroll")

    with pytest.raises(PlanningError) as exc:
        DeterministicPlanner().plan(Goal("fishing.cast", "count", 50), registry, state, abilities)
    assert "待实测" in str(exc.value.diagnostics[0].message) or any(
        "无法补齐位置" in d.message for d in exc.value.diagnostics
    )


def test_no_progress_ability_has_explicit_diagnostic():
    registry = _registry()
    abilities = _abilities(registry)
    state = _state("forest_city.diana", "fishing_rod")
    with pytest.raises(PlanningError) as exc:
        DeterministicPlanner().plan(Goal("missing.progress", "count", 1), registry, state, abilities)
    assert "缺少可推进目标" in str(exc.value)


def test_validator_rejects_never_operation_and_reports_missing_position_fact():
    registry = _registry()
    abilities = _abilities(registry)
    state = _state("forest_city.diana", "fishing_rod")
    plan = DeterministicPlanner().plan(Goal("fishing.cast", "count", 1), registry, state, abilities)
    bad_step = replace(
        plan.steps[-1],
        risk="never",
        requires={"position": {"at": "forest_city.missing_anchor"}, "items": {"missing_item": 1}},
    )
    bad_plan = replace(plan, steps=plan.steps[:-1] + (bad_step,))

    result = validate_plan(bad_plan, abilities, registry)
    assert not result.valid
    assert any("永不执行" in err for err in result.errors)
    assert any("forest_city.missing_anchor" in item for item in result.missing)
    assert any("missing_item" in item for item in result.missing)
