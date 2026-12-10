"""浮窗 warmup 编排与安全闸门单元测试。"""

import threading
import time

import pytest

from GameBot.runner.ui.float_window import _cleanup_unused_warmup, _run_task_after_countdown


def _noop_progress(text):
    pass


def _noop_lines(lines):
    pass


def test_warmup_result_passed_only_after_countdown_even_if_warmup_done():
    stop_event = threading.Event()
    countdown_done = threading.Event()
    warmup_done = threading.Event()
    warmup_done.set()  # warmup 即使早已完成，也不能越过 countdown 安全闸门
    warmup_state = {"result": {"plan": "prepared"}, "error": None}
    task_started = {"value": False}
    calls = []

    def task(stop, progress, warmup_result=None):
        calls.append((stop, progress, warmup_result))

    thread = threading.Thread(
        target=_run_task_after_countdown,
        args=(task, stop_event, _noop_progress, _noop_lines, countdown_done),
        kwargs={
            "warmup_done_event": warmup_done,
            "warmup_state": warmup_state,
            "task_started": task_started,
        },
        daemon=True,
    )
    thread.start()
    time.sleep(0.15)
    assert calls == []

    countdown_done.set()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert task_started["value"] is True
    assert len(calls) == 1
    assert calls[0][2] == {"plan": "prepared"}


def test_existing_task_signature_without_warmup_is_unchanged():
    stop_event = threading.Event()
    countdown_done = threading.Event()
    countdown_done.set()
    calls = []

    def legacy_task(stop, progress):
        calls.append((stop, progress))

    assert _run_task_after_countdown(legacy_task, stop_event, _noop_progress, _noop_lines, countdown_done) is True
    assert calls == [(stop_event, _noop_progress)]


def test_warmup_failure_blocks_task_and_propagates():
    stop_event = threading.Event()
    countdown_done = threading.Event()
    countdown_done.set()
    warmup_done = threading.Event()
    warmup_done.set()
    warmup_error = ValueError("dm bridge failed")
    calls = []

    with pytest.raises(RuntimeError, match="启动预热失败") as exc_info:
        _run_task_after_countdown(
            lambda stop, progress, warmup_result=None: calls.append(warmup_result),
            stop_event,
            _noop_progress,
            _noop_lines,
            countdown_done,
            warmup_done_event=warmup_done,
            warmup_state={"result": None, "error": warmup_error},
        )

    assert exc_info.value.__cause__ is warmup_error
    assert calls == []


def test_stop_during_countdown_prevents_task_and_cleanup_receives_result():
    stop_event = threading.Event()
    countdown_done = threading.Event()
    warmup_done = threading.Event()
    warmup_done.set()
    warmup_state = {"result": object(), "error": None}
    calls = []

    stop_event.set()
    assert (
        _run_task_after_countdown(
            lambda stop, progress, warmup_result=None: calls.append(warmup_result),
            stop_event,
            _noop_progress,
            _noop_lines,
            countdown_done,
            warmup_done_event=warmup_done,
            warmup_state=warmup_state,
        )
        is False
    )
    assert calls == []

    class _FinishedThread:
        def is_alive(self):
            return False

        def join(self, timeout=None):
            pass

    cleaned = []
    assert _cleanup_unused_warmup(_FinishedThread(), warmup_state, {"value": False}, cleaned.append) is True
    assert cleaned == [warmup_state["result"]]
    assert _cleanup_unused_warmup(_FinishedThread(), warmup_state, {"value": True}, cleaned.append) is False
