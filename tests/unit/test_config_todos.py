"""todo 占位收集单元测试 — derive.collect_todos。"""

import pytest

from GameBot.config import TodoEntry, collect_todos

pytestmark = [pytest.mark.unit, pytest.mark.config]


def test_whole_entry_todo():
    """todo = true 表示整条占位，fields 为 None。"""
    cfg = {"scenes": {"forest_city": {"npcs": {"diana": {"coords": [1, 2], "todo": True}}}}}
    assert collect_todos(cfg) == [TodoEntry("scenes.forest_city.npcs.diana", None)]


def test_field_todo():
    """todo = [字段...] 表示指定字段占位。"""
    cfg = {"a": {"b": {"cd": 30, "time": 5, "todo": ["cd", "time"]}}}
    assert collect_todos(cfg) == [TodoEntry("a.b", ("cd", "time"))]


def test_todo_false_and_empty_ignored():
    """todo = false / 空列表视为无占位。"""
    cfg = {"a": {"todo": False}, "b": {"todo": []}, "c": {"x": 1}}
    assert collect_todos(cfg) == []


def test_prefix():
    """prefix 作为路径前缀拼接。"""
    assert collect_todos({"x": {"todo": True}}, "war3") == [TodoEntry("war3.x", None)]


def test_list_element_by_key():
    """列表内联表含 key 时路径用 [key]（优先于 id）。"""
    cfg = {
        "war3": {
            "jiubing2": {
                "items": [
                    {"id": 0, "key": "pickup", "cd": 0},
                    {"id": 4, "key": "menethil_scroll", "cd": 30, "todo": ["cd"]},
                ]
            }
        }
    }
    assert collect_todos(cfg) == [TodoEntry("war3.jiubing2.items[menethil_scroll]", ("cd",))]


def test_list_element_by_id():
    """无 key 但有 id 时路径用 [id]。"""
    cfg = {"items": [{"id": 3, "todo": True}]}
    assert collect_todos(cfg) == [TodoEntry("items[3]", None)]


def test_list_element_by_index():
    """既无 key 也无 id 时路径用下标。"""
    cfg = {"route": {"points": [{"coords": [1, 2]}, {"coords": [3, 4], "todo": True}]}}
    assert collect_todos(cfg) == [TodoEntry("route.points[1]", None)]


def test_nested_parent_first():
    """父节点与子节点都有占位时父在前。"""
    cfg = {"r": {"todo": ["from"], "points": [{"todo": True}]}}
    assert collect_todos(cfg) == [TodoEntry("r", ("from",)), TodoEntry("r.points[0]", None)]
