"""规划 YAML schema 与配置加载接入测试。"""

import copy

import pytest

from GameBot.config import config
from GameBot.config.system.planning_schema import validate_planning_config

pytestmark = [pytest.mark.unit]


def _cfg(planning):
    return {
        "war3": {
            "jiubing2": {
                "items": [{"id": 7, "key": "fishing_rod", "name": "鱼竿", "cd": 3}],
                "layers": {"ingame": {"name": "局内"}},
                "planning": planning,
            }
        }
    }


def _valid_planning():
    return {
        "goals": {
            "fishing_cast_count": {
                "type": "count",
                "key": "fishing.cast",
                "target": 50,
                "params": {"spots": ["forest_city.fishing_spot"]},
            }
        },
        "capabilities": {
            "fishing_cast_once": {
                "kind": "atomic",
                "requires": {
                    "position": {"any_of": ["forest_city.fishing_spot"]},
                    "items": {"fishing_rod": 1},
                },
                "effects": {"progress": {"key": "fishing.cast", "amount": 1}},
                "cost": {"time": 11},
                "risk": "normal",
            }
        },
        "rules": {
            "fishing_cast_progress": {
                "type": "progress_effect",
                "capability": "fishing_cast_once",
                "key": "fishing.cast",
                "amount": 1,
            }
        },
    }


def test_planning_schema_accepts_valid_yaml_shape():
    assert validate_planning_config(_cfg(_valid_planning())) == []


@pytest.mark.parametrize(
    "mutate, fragment",
    [
        (lambda p: p["goals"]["fishing_cast_count"].update({"target": 0}), "target"),
        (
            lambda p: p["goals"]["fishing_cast_count"]["params"].update({"spots": ["forest_city.missing"]}),
            "不存在的位置",
        ),
        (
            lambda p: p["capabilities"]["fishing_cast_once"]["requires"]["items"].update({"missing_item": 1}),
            "不存在的物品",
        ),
        (lambda p: p["capabilities"]["fishing_cast_once"].pop("effects"), "effects"),
        (lambda p: p["rules"]["fishing_cast_progress"].update({"capability": "missing"}), "不存在的能力"),
    ],
)
def test_planning_schema_rejects_illegal_goal_capability_and_rule_refs(mutate, fragment):
    planning = _valid_planning()
    mutate(planning)
    errors = validate_planning_config(_cfg(planning))
    assert any(fragment in err for err in errors)


def test_planning_schema_accepts_anchor_tag_references():
    planning = _valid_planning()
    planning["capabilities"]["fishing_cast_once"]["requires"]["position"] = {"any_tag": "fishing_spot"}

    assert validate_planning_config(_cfg(planning)) == []


def test_planning_schema_rejects_unknown_position_tags():
    planning = _valid_planning()
    planning["capabilities"]["fishing_cast_once"]["requires"]["position"] = {"any_tag": "missing_tag"}
    errors = validate_planning_config(_cfg(planning))
    assert any("位置标签" in err and "missing_tag" in err for err in errors)


def test_planning_config_is_loaded_in_real_task_closure():
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing")
    planning = copy.deepcopy(cfg["war3"]["jiubing2"]["planning"])
    assert planning["goals"]["fishing_cast_count"]["target"] == 50
    assert "fishing_cast_once" in planning["capabilities"]
