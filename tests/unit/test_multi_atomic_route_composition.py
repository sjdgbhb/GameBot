# -*- coding: utf-8 -*-
"""多原子任务路线组合语义测试。"""

import copy

import pytest

from GameBot.runner.tasks.war3.jiubing2.route_composition import compose_atomic_route_points

pytestmark = [pytest.mark.unit, pytest.mark.config]


def _pt(desc, x, y, time=1, walk_mode=1, first_kill=False):
    point = {
        "desc": desc,
        "mini_coords": [332, 845],
        "coords": [x, y],
        "walk_mode": walk_mode,
        "time": time,
    }
    if first_kill:
        point["first_kill"] = True
    return point


VENOMOUS_POINTS = [
    _pt("农场上部", 1302, 244, time=3, walk_mode=0),
    _pt("毒蛇1", 1400, 210, first_kill=True),
    _pt("毒蛇2", 1261, 337),
    _pt("农场下部入口小道", 875, 658, time=2),
    _pt("村民杰菲特附近", 1046, 245, time=2, walk_mode=2),
]

LITTLE_POINTS = [
    _pt("农场下部入口小道", 875, 658, time=3),
    _pt("小炎蛇", 537, 630, time=10, first_kill=True),
    _pt("村民杰菲特附近", 1046, 245, time=10),
]

ROUTE_SEGMENTS = [
    {"route": "venomous_snake", "tasks": ["venomous_snake", "snake_egg"], "points": VENOMOUS_POINTS},
    {"route": "little_flame_snake", "tasks": ["little_flame_snake"], "points": LITTLE_POINTS},
]

ALL_KEYS = ["venomous_snake", "snake_egg", "little_flame_snake"]


def _segments():
    return copy.deepcopy(ROUTE_SEGMENTS)


class TestComposeAtomicRoutePoints:
    def test_shared_route_is_composed_once(self):
        """毒蛇/蛇蛋映射到同一路线片段时，组合结果只走一次毒蛇路线。"""
        points = compose_atomic_route_points(_segments(), ALL_KEYS)
        descs = [p["desc"] for p in points]
        assert descs == [
            "农场上部",
            "毒蛇1",
            "毒蛇2",
            "农场下部入口小道",
            "小炎蛇",
            "村民杰菲特附近",
        ]

    def test_intermediate_return_and_duplicate_boundary_are_removed(self):
        """衔接后续路线时去掉中间返程点，并去重相同交界点。"""
        points = compose_atomic_route_points(_segments(), ALL_KEYS)
        assert [p["desc"] for p in points].count("农场下部入口小道") == 1
        assert [p["desc"] for p in points].count("村民杰菲特附近") == 1
        # 中间路线末端的返程点被移除；最终返程点来自最后一条路线
        assert points[-1]["time"] == 10

    def test_interval_start_is_expanded_to_all_tasks_mapped_to_segment(self):
        """路线片段第一个杀怪点应记录配置中映射到该片段的所有任务。"""
        points = compose_atomic_route_points(_segments(), ALL_KEYS)
        by_desc = {p["desc"]: p for p in points}
        assert by_desc["毒蛇1"]["interval_start"] == ["venomous_snake", "snake_egg"]
        assert by_desc["小炎蛇"]["interval_start"] == ["little_flame_snake"]

    def test_subset_uses_only_segments_with_active_tasks(self):
        """只执行小炎蛇时退化为小炎蛇路线片段，不夹带毒蛇路线。"""
        points = compose_atomic_route_points(_segments(), ["little_flame_snake"])
        assert [p["desc"] for p in points] == ["农场下部入口小道", "小炎蛇", "村民杰菲特附近"]
        assert points[1]["interval_start"] == ["little_flame_snake"]

    def test_shared_route_subset_keeps_final_return_point(self):
        """只执行蛇蛋时走完整毒蛇路线；共享怪物刷新仍同步记录毒蛇计时。"""
        points = compose_atomic_route_points(_segments(), ["snake_egg"])
        assert [p["desc"] for p in points] == [
            "农场上部",
            "毒蛇1",
            "毒蛇2",
            "农场下部入口小道",
            "村民杰菲特附近",
        ]
        assert points[1]["interval_start"] == ["venomous_snake", "snake_egg"]

    def test_segment_order_controls_execution_order(self):
        """组合顺序来自 route_segments 配置顺序，而不是脚本或接取顺序。"""
        segments = list(reversed(_segments()))
        points = compose_atomic_route_points(segments, ALL_KEYS)
        assert [p["desc"] for p in points][:3] == ["农场下部入口小道", "小炎蛇", "农场上部"]

    def test_duplicate_route_segment_rejected(self):
        segments = _segments() + [copy.deepcopy(_segments()[0])]
        with pytest.raises(ValueError, match="重复"):
            compose_atomic_route_points(segments, ALL_KEYS)

    def test_no_active_tasks_returns_empty(self):
        assert compose_atomic_route_points(_segments(), []) == []


class _FakeWar3:
    def __init__(self):
        self.moves = []

    def move_to_minimap_point(self, mini_coords, coords, mode, wait_time, stop_event=None):
        self.moves.append((mini_coords, coords, mode, wait_time))


class _FakeDm:
    def key_press_char(self, _key):
        pass


class _FakeMonitor:
    pass


class TestMultiAtomicSharedRoute:
    def test_run_shared_route_uses_configured_route_segments(self):
        """运行层只读编排配置 route_segments，不从脚本推导个人成就路线。"""
        from GameBot.runner.tasks.war3.jiubing2.base import MultiAtomicLoopTask

        task = MultiAtomicLoopTask.__new__(MultiAtomicLoopTask)
        task.cfg = {"orchestration": {"route_segments": _segments()}}
        task.full_cfg = {"war3": {"jiubing2": {}}}
        task.war3 = _FakeWar3()
        task.dm = _FakeDm()
        task.war3_cfg = {"general_time": 0}
        task.nearby_cleaner = None
        task._stop_event = None
        task._states = {}

        task._run_shared_route(ALL_KEYS, _FakeMonitor(), hwnd=1)

        assert len(task.war3.moves) == 6
        assert task._states["venomous_snake"].interval_start_at > 0
        assert task._states["snake_egg"].interval_start_at > 0
        assert task._states["little_flame_snake"].interval_start_at > 0


class TestMultiAtomicVariantSelection:
    """声望城市 variants 选择：运行层只消费 selected 对应方案。"""

    def _task(self, cfg):
        from GameBot.runner.tasks.war3.jiubing2.base import MultiAtomicLoopTask

        task = MultiAtomicLoopTask.__new__(MultiAtomicLoopTask)
        task.cfg = cfg
        return task

    def test_selected_variant_controls_atomic_tasks_and_route_segments(self):
        cfg = {
            "selected": "combo",
            "variants": [
                {
                    "key": "single",
                    "atomic_tasks": [{"key": "task_a"}],
                    "route_segments": [{"route": "route_a", "tasks": ["task_a"], "points": []}],
                },
                {
                    "key": "combo",
                    "atomic_tasks": [{"key": "task_b"}, {"key": "task_c"}],
                    "route_segments": [{"route": "route_bc", "tasks": ["task_b", "task_c"], "points": []}],
                },
            ],
        }
        task = self._task(cfg)
        assert [spec["key"] for spec in task._atomic_specs()] == ["task_b", "task_c"]
        assert task._route_segments()[0]["route"] == "route_bc"

    def test_missing_selected_falls_back_to_first_variant(self):
        cfg = {
            "variants": [
                {
                    "key": "single",
                    "atomic_tasks": [{"key": "task_a"}],
                    "route_segments": [{"route": "route_a", "tasks": ["task_a"], "points": []}],
                }
            ]
        }
        task = self._task(cfg)
        assert [spec["key"] for spec in task._atomic_specs()] == ["task_a"]

    def test_legacy_atomic_task_shape_is_synthesized_for_compatibility(self):
        cfg = {
            "atomic_task": "legacy_task",
            "route": "legacy_route",
            "points": [{"desc": "p", "mini_coords": [1, 1], "coords": [2, 2]}],
        }
        task = self._task(cfg)
        assert [spec["key"] for spec in task._atomic_specs()] == ["legacy_task"]
        segment = task._route_segments()[0]
        assert segment["route"] == "legacy_route"
        assert segment["tasks"] == ["legacy_task"]
        assert segment["points"]


def _multi_reputation_task(cfg, full_cfg=None):
    from GameBot.runner.tasks.war3.jiubing2.base import MultiReputationTask

    task = MultiReputationTask.__new__(MultiReputationTask)
    task.cfg = cfg
    task.full_cfg = full_cfg or {}
    task.atomic_name = "测试"
    return task


def test_multi_reputation_effective_times_is_target_reputation():
    """多原子声望主循环的 target 是声望点数，不再反推为提交次数。"""
    task = _multi_reputation_task(
        {
            "target_reputation": 150,
            "reputation_per_run": 5,
            "selected": "combo",
            "variants": [{"key": "combo", "atomic_tasks": [{"key": "task_a"}]}],
        }
    )
    assert task._effective_times() == 150


def test_multi_reputation_progress_uses_atomic_task_rewards():
    """同一轮提交多个原子任务时，按各原子任务声望收益加权累计。"""
    cfg = {
        "target_reputation": 150,
        "reputation_per_run": 5,
        "selected": "combo",
        "variants": [{"key": "combo", "atomic_tasks": [{"key": "task_a"}, {"key": "task_b"}]}],
    }
    full_cfg = {
        "war3": {
            "jiubing2": {
                "tasks": {
                    "atomic": {
                        "task_a": {"reputation_per_run": 10},
                        "task_b": {"reputation_per_run": 5},
                    }
                }
            }
        }
    }
    task = _multi_reputation_task(cfg, full_cfg)
    assert task._atomic_reputation("task_a") == 10
    assert task._atomic_reputation("task_b") == 5
    assert task._submission_progress(["task_a", "task_b"]) == 15


def test_multi_reputation_orchestration_reward_overrides_atomic_config():
    """编排层 atomic_tasks 的 reputation_per_run 可覆盖原子任务默认值。"""
    cfg = {
        "selected": "combo",
        "variants": [
            {"key": "combo", "atomic_tasks": [{"key": "task_a", "reputation_per_run": 8}]}
        ],
    }
    full_cfg = {"war3": {"jiubing2": {"tasks": {"atomic": {"task_a": {"reputation_per_run": 10}}}}}}
    task = _multi_reputation_task(cfg, full_cfg)
    assert task._atomic_reputation("task_a") == 8
    assert task._submission_progress(["task_a"]) == 8


def test_multi_reputation_falls_back_to_variant_then_city_default():
    """原子任务未配置收益时，沿用选中方案覆盖，再回退城市级缺省值。"""
    cfg = {
        "reputation_per_run": 5,
        "selected": "combo",
        "variants": [
            {"key": "combo", "reputation_per_run": 10, "atomic_tasks": [{"key": "task_a"}]}
        ],
    }
    task = _multi_reputation_task(cfg, {})
    assert task._atomic_reputation("task_a") == 10

    cfg["variants"][0].pop("reputation_per_run")
    assert task._atomic_reputation("task_a") == 5
