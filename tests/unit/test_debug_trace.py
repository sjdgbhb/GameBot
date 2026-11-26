"""debug_trace 同步诊断工具单元测试。"""

from GameBot.utils.debug_trace import trace, trace_enabled


def test_trace_disabled_by_default(monkeypatch, tmp_path):
    target = tmp_path / "trace.log"
    monkeypatch.delenv("GAMEBOT_WGC_TRACE", raising=False)
    monkeypatch.setenv("GAMEBOT_WGC_TRACE_FILE", str(target))

    assert not trace_enabled()
    trace("should_not_write")
    assert not target.exists()


def test_trace_enabled_writes_synchronously(monkeypatch, tmp_path):
    target = tmp_path / "trace.log"
    monkeypatch.setenv("GAMEBOT_WGC_TRACE", "1")
    monkeypatch.setenv("GAMEBOT_WGC_TRACE_FILE", str(target))

    assert trace_enabled()
    trace("unit_test_event")

    content = target.read_text(encoding="utf-8")
    assert "unit_test_event" in content
    assert "pid=" in content
    assert "tid=" in content
