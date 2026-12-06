"""个人成就路线组合的真实配置集成验证。"""

from pathlib import Path

import pytest

from GameBot.config import config
from GameBot.config.system.derive import get_task_view
from GameBot.runner.tasks.war3.jiubing2.route_composition import compose_atomic_route_points

pytestmark = [pytest.mark.integration, pytest.mark.config]

TASK_NAME = "war3.jiubing2.tasks.achievements.personal"
ATOMIC_PATH = ("war3", "jiubing2", "tasks", "atomic")


def _nested(cfg, path):
    node = cfg
    for part in path:
        node = node[part]
    return node


def test_personal_is_composition_not_route_entity_owner():
    """个人成就自身不引用路线；任务视图也不能误继承某个原子任务的单一路线。"""
    cfg = config.load_task(TASK_NAME)
    personal = _nested(cfg, TASK_NAME.split("."))
    assert "route" not in personal
    assert "points" not in personal

    view = get_task_view(cfg, TASK_NAME)
    assert "route" not in view
    assert "points" not in view


def test_snake_egg_uses_shared_venomous_route():
    """蛇蛋与毒蛇统一引用 venomous_snake，且注入点阵完全一致。"""
    cfg = config.load_task(TASK_NAME)
    atomic = _nested(cfg, ATOMIC_PATH)
    venomous = atomic["venomous_snake"]
    snake_egg = atomic["snake_egg"]
    assert venomous["route"] == "venomous_snake"
    assert snake_egg["route"] == "venomous_snake"
    assert snake_egg["points"] == venomous["points"]
    assert "毒蛇6" in [p["desc"] for p in venomous["points"]]


def test_personal_composes_venomous_and_little_routes():
    """三任务全执行时组合为毒蛇路线接小炎蛇路线，不产生 personal 副本。"""
    cfg = config.load_task(TASK_NAME)
    view = get_task_view(cfg, TASK_NAME)
    specs = view["orchestration"]["atomic_tasks"]
    keys = [spec["key"] for spec in specs]
    segments = view["orchestration"]["route_segments"]
    assert [(segment["route"], segment["tasks"]) for segment in segments] == [
        ("venomous_snake", ["venomous_snake", "snake_egg"]),
        ("little_flame_snake", ["little_flame_snake"]),
    ]

    points = compose_atomic_route_points(segments, keys)
    assert [p["desc"] for p in points] == [
        "农场上部",
        "毒蛇1",
        "毒蛇2",
        "毒蛇3",
        "农场下部",
        "毒蛇4",
        "毒蛇5",
        "毒蛇6",
        "农场下部入口小道",
        "小炎蛇",
        "村民杰菲特附近",
    ]
    by_desc = {p["desc"]: p for p in points}
    assert by_desc["毒蛇1"]["interval_start"] == ["venomous_snake", "snake_egg"]
    assert by_desc["小炎蛇"]["interval_start"] == ["little_flame_snake"]


def test_redundant_route_files_removed():
    """personal/snake_egg 不再是独立路线实体。"""
    routes_dir = Path("src/GameBot/config/data/war3/jiubing2/routes")
    assert not (routes_dir / "personal.yaml").exists()
    assert not (routes_dir / "snake_egg.yaml").exists()
