"""启动分阶段计时工具单元测试。"""

import time

from GameBot.runner.startup_trace import StartupTrace


def test_from_env_uses_launcher_injected_timestamp(monkeypatch):
    launch_ts = time.time() - 2.0
    monkeypatch.setenv("GAMEBOT_LAUNCH_TS", str(launch_ts))
    trace = StartupTrace.from_env()
    stage = trace.mark("imports_done")
    assert trace.launch_wall_ts == launch_ts
    assert stage.since_launch_wall >= 2.0


def test_from_env_falls_back_for_missing_or_invalid_timestamp(monkeypatch):
    monkeypatch.delenv("GAMEBOT_LAUNCH_TS", raising=False)
    before = time.time()
    missing = StartupTrace.from_env()
    assert before <= missing.launch_wall_ts <= time.time()

    monkeypatch.setenv("GAMEBOT_LAUNCH_TS", "not-a-number")
    invalid = StartupTrace.from_env()
    assert invalid.launch_wall_ts != "not-a-number"
    assert invalid.launch_wall_ts >= before


def test_stage_order_duration_and_summary():
    wall_values = iter([101.0, 103.5, 103.6, 104.0])
    perf_values = iter([10.0, 11.0, 13.5, 13.6])
    trace = StartupTrace(100.0, wall_clock=lambda: next(wall_values), monotonic_clock=lambda: next(perf_values))

    first = trace.mark("config_loaded")
    second = trace.mark("plan_ready")
    duplicate = trace.mark("config_loaded")

    assert first.since_launch_wall == 1.0
    assert second.since_launch_wall == 3.5
    assert second.since_trace_perf == 3.5
    assert [s.name for s in trace.stages] == ["config_loaded", "plan_ready"]
    assert duplicate.name == "config_loaded"
    summary = trace.summary()
    assert "config_loaded=+1.000s" in summary
    assert "plan_ready=+3.500s" in summary
    assert "now=+4.000s" in summary
