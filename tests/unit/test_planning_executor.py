"""规划执行层单元测试。"""

import inspect
from unittest.mock import MagicMock

import pytest

from GameBot.config import config
from GameBot.runner.planning import executor as executor_module
from GameBot.runner.planning.executor import FishingPlanningTask, PlanExecutionLoop, PreparedFishingPlan
from GameBot.runner.planning.model import (
    RESULT_SUCCESS,
    RESULT_UNCERTAIN,
    CandidatePlan,
    ExecutionResult,
    Goal,
    Observation,
    PlanStep,
    RuntimeState,
    semantic_position_value,
)
from GameBot.runner.startup_trace import StartupTrace

pytestmark = [pytest.mark.unit]


def _goal(target=1):
    return Goal(key="fishing.cast", type="count", target=target)


def _step(index=1, requires=None):
    return PlanStep(
        index=index,
        kind="ability",
        capability="fishing_cast_once",
        requires=requires or {},
        cost=1,
    )


def _plan(steps, target=1):
    return CandidatePlan(goal=_goal(target), steps=tuple(steps), total_cost=len(steps))


def _loop_state(position="forest_city.fishing_spot"):
    state = RuntimeState.for_instance("玩家甲", "实例1")
    state.set_position(position, confidence=1.0)
    return state


def test_execution_loop_stops_after_goal_and_skips_remaining_steps():
    facts = MagicMock()
    facts.covers.return_value = True
    state = _loop_state()
    handler = MagicMock()
    handler.execute.return_value = ExecutionResult(
        RESULT_SUCCESS,
        (Observation("progress", "fishing.cast", 1),),
    )
    loop = PlanExecutionLoop(facts, state, {"fishing_cast_once": handler})
    plan = _plan([_step(1), _step(2)], target=1)

    report = loop.execute(plan)

    assert report.status == "completed"
    assert report.completed_steps == 1
    assert handler.execute.call_count == 1
    assert state.progress_value("fishing.cast") == 1


def _ocr_prewarm_task():
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing_planning")
    return FishingPlanningTask(cfg, dm=MagicMock(), ocr_client=MagicMock())


def test_ocr_prewarm_skipped_when_no_needs_ocr_ability():
    """计划内能力均未声明关键 OCR 依赖时不预热（懒加载留给首次实际调用）。"""
    task = _ocr_prewarm_task()
    handlers = {"fishing_cast_once": MagicMock(needs_ocr=False), "use_item": MagicMock(needs_ocr=False)}

    task._prewarm_ocr(_plan([_step(1)]), handlers)

    task.ocr_client.start.assert_not_called()


def test_ocr_prewarm_runs_when_plan_uses_needs_ocr_ability():
    """计划用到声明 needs_ocr 的能力时预热引擎。"""
    task = _ocr_prewarm_task()
    handlers = {"fishing_cast_once": MagicMock(needs_ocr=True)}

    task._prewarm_ocr(_plan([_step(1)]), handlers)

    task.ocr_client.start.assert_called_once_with()


def test_ocr_prewarm_skipped_when_needs_ocr_ability_not_in_plan():
    """needs_ocr 能力不在本计划步骤内同样不预热。"""
    task = _ocr_prewarm_task()
    handlers = {"fishing_cast_once": MagicMock(needs_ocr=False), "other": MagicMock(needs_ocr=True)}

    task._prewarm_ocr(_plan([_step(1)]), handlers)

    task.ocr_client.start.assert_not_called()


def test_execution_loop_pauses_when_item_precondition_missing():
    facts = MagicMock()
    state = _loop_state()
    handler = MagicMock()
    loop = PlanExecutionLoop(facts, state, {"fishing_cast_once": handler})
    step = _step(1, requires={"items": {"fishing_rod": 1}})

    report = loop.execute(_plan([step]))

    assert report.status == "paused"
    assert "item:fishing_rod" in report.missing
    handler.execute.assert_not_called()


def test_execution_loop_pauses_when_position_precondition_no_longer_matches():
    facts = MagicMock()
    facts.covers.return_value = False
    state = _loop_state(position="tavern.spawn")
    handler = MagicMock()
    loop = PlanExecutionLoop(facts, state, {"fishing_cast_once": handler})
    step = _step(1, requires={"position": {"at": "forest_city.fishing_spot"}})

    report = loop.execute(_plan([step]))

    assert report.status == "paused"
    assert "position:forest_city.fishing_spot" in report.missing
    handler.execute.assert_not_called()


def test_execution_loop_checks_position_tag_requirements():
    facts = MagicMock()
    facts.position_has_tag.return_value = False
    state = _loop_state(position="forest_city.diana")
    handler = MagicMock()
    loop = PlanExecutionLoop(facts, state, {"fishing_cast_once": handler})
    step = _step(1, requires={"position": {"any_tag": "fishing_spot"}})

    report = loop.execute(_plan([step]))

    assert report.status == "paused"
    assert "position_tag:fishing_spot" in report.missing
    handler.execute.assert_not_called()


def test_execution_loop_accepts_position_tag_match():
    facts = MagicMock()
    facts.position_has_tag.return_value = True
    state = _loop_state(position="menethil.fishing_spot")
    handler = MagicMock()
    handler.execute.return_value = ExecutionResult(RESULT_SUCCESS, (Observation("progress", "fishing.cast", 1),))
    loop = PlanExecutionLoop(facts, state, {"fishing_cast_once": handler})
    step = _step(1, requires={"position": {"any_tag": "fishing_spot"}})

    report = loop.execute(_plan([step]))

    assert report.status == "completed"
    facts.position_has_tag.assert_called_once_with("menethil.fishing_spot", "fishing_spot")
    handler.execute.assert_called_once()


def test_execution_loop_accepts_semantic_position_tag_without_anchor_lookup():
    facts = MagicMock()
    facts.position_has_tag.return_value = False
    state = _loop_state(position=semantic_position_value("fishing_spot"))
    handler = MagicMock()
    handler.execute.return_value = ExecutionResult(RESULT_SUCCESS, (Observation("progress", "fishing.cast", 1),))
    loop = PlanExecutionLoop(facts, state, {"fishing_cast_once": handler})
    step = _step(1, requires={"position": {"any_tag": "fishing_spot"}})

    report = loop.execute(_plan([step]))

    assert report.status == "completed"
    facts.position_has_tag.assert_not_called()
    handler.execute.assert_called_once()


def test_execution_loop_pauses_on_uncertain_result():
    facts = MagicMock()
    state = _loop_state()
    handler = MagicMock()
    handler.execute.return_value = ExecutionResult(RESULT_UNCERTAIN, message="无法确认")
    loop = PlanExecutionLoop(facts, state, {"fishing_cast_once": handler})

    report = loop.execute(_plan([_step(1)]))

    assert report.status == "paused"
    assert "需要重规划或人工处理" in report.reason


def test_fishing_planning_task_lifecycle_order_with_mocks():
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing_planning")
    dm = MagicMock()
    ocr = MagicMock()
    events = []

    task = FishingPlanningTask(cfg, dm=dm, ocr_client=ocr)
    task.war3.prepare_game_window = MagicMock(side_effect=lambda: events.append("prepare") or 123)
    task.build_plan = MagicMock(return_value=_plan([_step(1)]))

    cm = MagicMock()
    cm.__enter__.side_effect = lambda: events.append("bind_enter")
    cm.__exit__.side_effect = lambda *args: events.append("bind_exit")

    def bind_window(*args, **kwargs):
        events.append("bind_call")
        return cm

    dm.bind_window.side_effect = bind_window
    ocr.start.side_effect = lambda: events.append("ocr_start")
    handler = MagicMock()
    handler.execute.side_effect = lambda *args: (
        events.append("execute")
        or ExecutionResult(
            RESULT_SUCCESS,
            (Observation("progress", "fishing.cast", 1),),
        )
    )
    task._build_handlers = MagicMock(
        return_value={"fishing_cast_once": handler, "use_item": handler, "move_edge": handler}
    )

    report = task.run()

    assert report.status == "completed"
    assert events == ["prepare", "bind_call", "bind_enter", "ocr_start", "execute", "bind_exit"]
    task._build_handlers.assert_called_once()


def test_executor_module_owns_lifecycle_but_not_dm_bridge_environment():
    source = inspect.getsource(executor_module)
    assert "prepare_game_window" in source
    assert "bind_window" in source
    assert ".venv-dm" not in source
    assert "pip install" not in source


def test_manual_position_override_generates_fishing_only_plan_without_travel_steps():
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing_planning")
    task = FishingPlanningTask(cfg, dm=MagicMock(), ocr_client=MagicMock(), initial_position="forest_city.fishing_spot")

    plan = task.build_plan()

    assert plan.steps
    assert all(step.kind == "ability" for step in plan.steps)
    assert all(step.capability == "fishing_cast_once" for step in plan.steps)


def test_semantic_position_tag_generates_fishing_only_plan_as_user_fact():
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing_planning")
    task = FishingPlanningTask(cfg, dm=MagicMock(), ocr_client=MagicMock(), initial_position_tag="fishing_spot")

    plan = task.build_plan()

    assert task.state.position.value == semantic_position_value("fishing_spot")
    assert task.state.position.source == "user"
    assert task.state.position.confidence == 1.0
    assert plan.steps
    assert all(step.kind == "ability" for step in plan.steps)
    assert all(step.capability == "fishing_cast_once" for step in plan.steps)


def test_entry_position_argument_is_separated_from_profile_args():
    from GameBot.runner.tasks.war3.jiubing2.others.fishing_planning import split_position_arg

    position, rest = split_position_arg(["--profile", "方案A", "--position", "forest_city.fishing_spot"])

    assert position == "forest_city.fishing_spot"
    assert rest == ["--profile", "方案A"]


def test_entry_at_tag_argument_is_separated_from_profile_args():
    from GameBot.runner.tasks.war3.jiubing2.others.fishing_planning import split_launch_position_args

    position, position_tag, rest = split_launch_position_args(["--profile", "方案A", "--at-tag", "fishing_spot"])

    assert position is None
    assert position_tag == "fishing_spot"
    assert rest == ["--profile", "方案A"]


def test_entry_position_anchor_and_tag_are_mutually_exclusive():
    from GameBot.runner.tasks.war3.jiubing2.others.fishing_planning import split_launch_position_args

    with pytest.raises(ValueError, match="只能二选一"):
        split_launch_position_args(["--position", "forest_city.fishing_spot", "--at-tag", "fishing_spot"])


def test_fishing_planning_entry_builds_plan_offline_without_touching_dm():
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing_planning")
    dm = MagicMock()
    task = FishingPlanningTask(cfg, dm=dm, ocr_client=MagicMock())

    plan = task.build_plan()

    assert sum(1 for step in plan.steps if step.capability == "fishing_cast_once") == 50
    assert any(step.kind in ("move_edge", "use_item") for step in plan.steps)
    assert not dm.method_calls


def _mock_successful_window_run(task, handler):
    cm = MagicMock()
    task.dm.bind_window.return_value = cm
    task.war3.prepare_game_window = MagicMock(return_value=123)
    task.war3.center_hero = MagicMock()
    handler.needs_ocr = False
    handler.execute.return_value = ExecutionResult(
        RESULT_SUCCESS,
        (Observation("progress", "fishing.cast", 1),),
    )
    task._build_handlers = MagicMock(
        return_value={"fishing_cast_once": handler, "use_item": handler, "move_edge": handler}
    )


def test_prepared_run_reuses_plan_and_facts_without_repeated_load_all(monkeypatch):
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing_planning")
    task = FishingPlanningTask(cfg, dm=MagicMock(), ocr_client=MagicMock())
    handler = MagicMock()
    _mock_successful_window_run(task, handler)
    prepared = PreparedFishingPlan(plan=_plan([_step(1)]), facts=MagicMock())
    task.build_plan = MagicMock(side_effect=AssertionError("prepared run 不得重复 build_plan"))
    load_all = MagicMock(side_effect=AssertionError("prepared run 不得重复 load_all"))
    monkeypatch.setattr(executor_module.EntityRegistry, "load_all", load_all)

    report = task.run(prepared=prepared)

    assert report.status == "completed"
    task.build_plan.assert_not_called()
    load_all.assert_not_called()
    handler.execute.assert_called_once()


def test_startup_trace_records_required_stages_in_order():
    trace = StartupTrace()
    trace.mark("imports_done")
    trace.mark("warmup_started")
    trace.mark("config_loaded")
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing_planning")
    task = FishingPlanningTask(cfg, dm=MagicMock(), ocr_client=MagicMock(), startup_trace=trace)
    prepared = task.prepare()
    prepared = PreparedFishingPlan(plan=_plan([_step(1)]), facts=prepared.facts)
    trace.mark("countdown_done")
    handler = MagicMock()
    _mock_successful_window_run(task, handler)

    report = task.run(prepared=prepared)

    assert report.status == "completed"
    assert [stage.name for stage in trace.stages] == [
        "imports_done",
        "warmup_started",
        "config_loaded",
        "dm_bridge_ready",
        "facts_ready",
        "plan_ready",
        "countdown_done",
        "prepare_window_done",
        "bind_enter",
        "first_game_action",
    ]


def test_run_skips_redundant_center_hero_when_first_step_is_use_item():
    cfg = config.load_task("war3.jiubing2.tasks.others.fishing_planning")
    task = FishingPlanningTask(cfg, dm=MagicMock(), ocr_client=MagicMock())
    handler = MagicMock()
    _mock_successful_window_run(task, handler)
    use_item_step = PlanStep(index=1, kind="use_item", capability="use_item:menethil_scroll", requires={}, cost=1)
    prepared = PreparedFishingPlan(plan=_plan([use_item_step]), facts=MagicMock())

    report = task.run(prepared=prepared)

    assert report.status == "completed"
    task.war3.center_hero.assert_not_called()
    handler.execute.assert_called_once()
