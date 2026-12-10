# -*- coding: utf-8 -*-
"""原子任务公共状态机与 -rw 验证规则测试。"""

import time
from unittest.mock import MagicMock

import pytest

from GameBot.runner.tasks.war3.jiubing2.atomic.state import AtomicTaskState, TaskPopupInspector

pytestmark = [pytest.mark.unit]


class _War3:
    @staticmethod
    def _normalize_ocr(text):
        return (text or "").replace("\n", "").replace("\r", "")


def _inspector():
    full_cfg = {"war3": {"jiubing2": {"task_popup": {"complete_keyword": "已完成"}}}}
    return TaskPopupInspector(MagicMock(), _War3(), full_cfg, {"general_time": 0})


class TestTaskPopupInspector:
    def test_status_matching_by_task_name(self):
        inspector = _inspector()
        lines = ["毒蛇 3/10", "小炎蛇 已完成"]
        assert inspector.status_for(lines, "毒蛇") == "active"
        assert inspector.status_for(lines, "小炎蛇") == "complete"
        assert inspector.status_for(lines, "蛇蛋") == "absent"

    def test_progress_matching(self):
        inspector = _inspector()
        assert inspector.progress_for(["毒蛇 3/10"], "毒蛇") == (3, 10)
        assert inspector.progress_for(["毒蛇 已完成"], "毒蛇") is None


class _FakeAtomic:
    _task_label = "假任务"
    _npc_key = "fake_npc"
    prerequisite_done = True

    def __init__(
        self, dm, war3, ui, combat, atomic_cfg, walk_time=None, nearby_cleaner=None, state=None, navigator=None
    ):
        self.cfg = atomic_cfg
        self.state = state

    @property
    def _npc(self):
        return {"coords": [100, 100], "mini_coords": [10, 10], "walk_offset": [0, 0]}


def _fake_task_cls(label, key):
    return type(
        f"Fake{key}",
        (_FakeAtomic,),
        {"_task_label": label, "_npc_key": f"npc_{key}", "prerequisite_done": True},
    )


def _make_multi(task):
    task.cfg = {
        "orchestration": {
            "atomic_tasks": [
                {"key": "venomous_snake", "walk_time": 0},
                {"key": "snake_egg", "walk_time": 0},
                {"key": "little_flame_snake", "walk_time": 0},
            ]
        }
    }
    task.full_cfg = {
        "war3": {
            "jiubing2": {
                "respawn_time": {"normal": 60, "elite": 120, "boss": 300},
                "tasks": {
                    "atomic": {
                        "venomous_snake": {"respawn_type": "normal"},
                        "snake_egg": {"respawn_type": "normal"},
                        "little_flame_snake": {"respawn_type": "boss"},
                    }
                },
            }
        }
    }
    task._states = {}
    task.war3_cfg = {"general_time": 0, "small_window_response_time": 0}
    task.dm = MagicMock()
    task.war3 = MagicMock()
    task.ui = MagicMock()
    task.combat = MagicMock()
    task.nearby_cleaner = None
    task.navigator = None
    task._stop_event = None
    return task


@pytest.fixture
def multi(monkeypatch):
    from GameBot.runner.tasks.war3.jiubing2 import base as base_module
    from GameBot.runner.tasks.war3.jiubing2.base import MultiAtomicLoopTask

    monkeypatch.setitem(base_module.ATOMIC_TASK_REGISTRY, "venomous_snake", _fake_task_cls("毒蛇", "venomous"))
    monkeypatch.setitem(base_module.ATOMIC_TASK_REGISTRY, "snake_egg", _fake_task_cls("蛇蛋", "egg"))
    monkeypatch.setitem(base_module.ATOMIC_TASK_REGISTRY, "little_flame_snake", _fake_task_cls("小炎蛇", "little"))
    return _make_multi(MultiAtomicLoopTask.__new__(MultiAtomicLoopTask))


class _StaticInspector:
    def __init__(self, queries):
        self.queries = list(queries)

    def query_lines(self, hwnd):
        return self.queries.pop(0) if self.queries else []

    @staticmethod
    def status_for(lines, label):
        for text in lines:
            if label in text:
                return "complete" if "已完成" in text else "active"
        return "absent"

    @staticmethod
    def progress_for(lines, label):
        return None


class TestMultiAtomicStateMachine:
    def test_interval_start_controls_readiness(self, multi):
        state = multi._state("venomous_snake")
        state.interval_start_at = time.time()
        assert not multi._is_task_interval_ready("venomous_snake", {"respawn_type": "normal"})
        state.interval_start_at = time.time() - 61
        assert multi._is_task_interval_ready("venomous_snake", {"respawn_type": "normal"})

    def test_objective_complete_only_needs_submit_not_interval(self, multi):
        state = multi._state("venomous_snake")
        state.interval_start_at = time.time()
        state.objective_complete = True
        assert multi._is_task_interval_ready("venomous_snake", {"respawn_type": "normal"})
        assert multi._min_interval_wait() == 0.0

    def test_accept_all_continues_in_progress_and_submit_only_complete(self, multi):
        inspector = _StaticInspector([["毒蛇 1/10", "蛇蛋 2/10", "小炎蛇 已完成"]])
        multi._popup_inspector = lambda: inspector
        multi._accept_group = MagicMock()

        route_keys, submit_keys = multi._accept_all(hwnd=1)

        assert route_keys == ["venomous_snake", "snake_egg"]
        assert submit_keys == ["venomous_snake", "snake_egg", "little_flame_snake"]
        multi._accept_group.assert_not_called()
        assert multi._state("venomous_snake").in_progress
        assert not multi._state("venomous_snake").objective_complete
        assert multi._state("little_flame_snake").objective_complete

    def test_new_accept_must_be_verified_by_task_name(self, multi):
        inspector = _StaticInspector(
            [
                [],  # 接取前：无进行中任务
                ["毒蛇 0/10"],  # 接取后：只有毒蛇验证成功
            ]
        )
        multi._popup_inspector = lambda: inspector
        multi._accept_group = MagicMock()

        route_keys, submit_keys = multi._accept_all(hwnd=1)

        assert route_keys == ["venomous_snake"]
        assert submit_keys == ["venomous_snake"]
        assert multi._state("venomous_snake").in_progress
        assert not multi._state("snake_egg").in_progress

    def test_submit_uses_exact_task_rows_not_row_count(self, multi):
        inspector = _StaticInspector([["蛇蛋 2/10", "小炎蛇 已完成"]])
        multi._popup_inspector = lambda: inspector
        multi._walk_to_npc = MagicMock()

        submitted = multi._submit_all(["venomous_snake", "snake_egg", "little_flame_snake"], hwnd=1)

        assert submitted == ["venomous_snake"]
        assert not multi._state("venomous_snake").in_progress
        assert multi._state("snake_egg").in_progress
        assert not multi._state("snake_egg").objective_complete
        assert multi._state("little_flame_snake").in_progress
        assert multi._state("little_flame_snake").objective_complete

    def test_walk_to_npc_delegates_cross_layer_return_to_atomic_task(self, multi):
        """提交阶段遇到 return_mode=navigate 的跨层任务时，不能在小地图直走 NPC。"""
        atomic_task = MagicMock()
        atomic_task.cfg = {"return_mode": "navigate"}

        multi._walk_to_npc(atomic_task, walk_time=0)

        atomic_task._walk_to_npc.assert_called_once_with()
        multi.war3.move_to_minimap_point.assert_not_called()


class TestAtomicLoopInterval:
    def test_objective_complete_bypasses_kill_interval(self):
        """目标已完成但未确认提交时，只补提交，不等待杀怪间隔。"""
        from GameBot.runner.tasks.war3.jiubing2.base import AtomicLoopTask

        task = AtomicLoopTask.__new__(AtomicLoopTask)
        task._atomic_state = AtomicTaskState(objective_complete=True, interval_start_at=time.time())
        task.atomic_cfg = {"respawn_type": "normal"}
        task.full_cfg = {"war3": {"jiubing2": {"respawn_time": {"normal": 60}}}}

        assert task._atomic_interval_remaining() == 0.0

    def test_respawn_type_reads_public_game_rule_table(self):
        """刷新秒数来自九兵公共规则表；原子任务只声明怪物类型。"""
        from GameBot.runner.tasks.war3.jiubing2.base import AtomicLoopTask

        task = AtomicLoopTask.__new__(AtomicLoopTask)
        task._atomic_state = AtomicTaskState(interval_start_at=time.time())
        task.atomic_cfg = {"respawn_type": "elite"}
        task.full_cfg = {"war3": {"jiubing2": {"respawn_time": {"normal": 60, "elite": 120, "boss": 300}}}}

        remaining = task._atomic_interval_remaining()
        assert 119.0 < remaining <= 120.0


class _CompletionEvent:
    def __init__(self):
        self._set = False

    def is_set(self):
        return self._set

    def set(self):
        self._set = True


class _InterruptingWar3:
    def __init__(self, complete_event):
        self.complete_event = complete_event
        self.calls = 0

    @staticmethod
    def _normalize_ocr(text):
        return text or ""

    def start_text_watcher(self, *_args, **_kwargs):
        return self.complete_event

    @staticmethod
    def stop_text_watcher(_event):
        return None

    def move_to_minimap_point(self, *_args, **_kwargs):
        self.calls += 1
        if self.calls == 1:
            self.complete_event.set()
            from GameBot.utils import StopTaskError

            raise StopTaskError("complete")
        return None


class _DummyAtomicTask:
    @staticmethod
    def make(war3):
        from GameBot.runner.tasks.war3.jiubing2.atomic.base import AtomicTaskBase

        class Dummy(AtomicTaskBase):
            _task_label = "假任务"

            @property
            def _npc(self):
                return {"coords": [0, 0], "mini_coords": [0, 0]}

        combat = MagicMock()
        combat.cfg = {"war3": {"jiubing2": {"atomic_task": {"complete_text": "已完成"}, "prompt_text": {}}}}
        combat.war3_cfg = {"general_time": 0}
        return Dummy(
            MagicMock(),
            war3,
            MagicMock(),
            combat,
            {
                "points": [
                    {"desc": "第一杀怪点", "mini_coords": [1, 1], "coords": [1, 1], "time": 0, "first_kill": True},
                    {"desc": "NPC附近", "mini_coords": [2, 2], "coords": [2, 2], "time": 0},
                ]
            },
        )


class TestAtomicFirstKillTiming:
    def test_completion_interrupt_does_not_move_interval_start_later(self, monkeypatch):
        """完成提示中断移动时，间隔起点仍是开始执行第一个杀怪点的时刻。"""
        from GameBot.runner.tasks.war3.jiubing2.atomic import base as atomic_base

        complete_event = _CompletionEvent()
        war3 = _InterruptingWar3(complete_event)
        task = _DummyAtomicTask.make(war3)
        times = iter([100.0, 101.0, 102.0, 103.0])
        monkeypatch.setattr(atomic_base.time, "time", lambda: next(times, 103.0))

        assert task._clear_route()
        assert task.state.interval_start_at == 100.0
