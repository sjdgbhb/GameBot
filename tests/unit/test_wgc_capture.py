"""WGC 启动参数兼容降级测试。"""

import sys
import types
from types import SimpleNamespace

import numpy as np
import pytest

import GameBot.runner.driver.wgc_capture as wgc_module
from GameBot.runner.driver.wgc_capture import WgcCapture
from GameBot.utils.exception_handler import CaptureError

BORDER_UNSUPPORTED = (
    "Capture session threw an exception: Graphics capture error: "
    "Toggling the capture border is not supported by the Graphics Capture API on this platform."
)
CURSOR_UNSUPPORTED = (
    "Capture session threw an exception: Graphics capture error: "
    "Toggling cursor capture is not supported by the Graphics Capture API on this platform."
)
MIN_INTERVAL_UNSUPPORTED = (
    "Capture session threw an exception: Graphics capture error: "
    "Setting a minimum update interval is not supported by the Graphics Capture API on this platform."
)


@pytest.fixture
def valid_window(monkeypatch):
    monkeypatch.setattr(wgc_module._user32, "IsWindow", lambda hwnd: True)
    monkeypatch.setattr(wgc_module._user32, "IsIconic", lambda hwnd: False)


def install_fake_windows_capture(monkeypatch, start_errors):
    instances = []

    class FakeWindowsCapture:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.frame_handler = None
            self.closed_handler = None
            instances.append(self)

        def start_free_threaded(self):
            index = len(instances) - 1
            if index < len(start_errors):
                raise Exception(start_errors[index])
            control = SimpleNamespace(stop=lambda: None, wait=lambda: None)
            frame = SimpleNamespace(frame_buffer=np.zeros((2, 2, 4), dtype=np.uint8))
            self.frame_handler(frame, control)
            return control

    fake_module = types.ModuleType("windows_capture")
    fake_module.WindowsCapture = FakeWindowsCapture
    monkeypatch.setitem(sys.modules, "windows_capture", fake_module)
    return instances


def test_start_falls_back_to_default_capture_settings(monkeypatch, valid_window):
    """Win10 不支持显式边框/光标/出帧间隔设置时，逐项降级为 None 后重试。"""
    instances = install_fake_windows_capture(
        monkeypatch,
        [BORDER_UNSUPPORTED, CURSOR_UNSUPPORTED, MIN_INTERVAL_UNSUPPORTED],
    )

    cap = WgcCapture(123, min_interval_ms=200)
    cap.start()

    assert [item.kwargs["draw_border"] for item in instances] == [False, None, None, None]
    assert [item.kwargs["cursor_capture"] for item in instances] == [False, False, None, None]
    assert [item.kwargs["minimum_update_interval"] for item in instances] == [200, 200, 200, None]
    assert all(item.kwargs["window_hwnd"] == 123 for item in instances)
    assert cap.frame_count() == 1


def test_start_does_not_retry_unrelated_error(monkeypatch, valid_window):
    """非兼容性启动错误不重试，仍按 CaptureError 抛出。"""
    instances = install_fake_windows_capture(monkeypatch, ["boom"])

    with pytest.raises(CaptureError, match="WGC 会话启动失败"):
        WgcCapture(123).start()

    assert len(instances) == 1
    assert instances[0].kwargs["draw_border"] is False
    assert instances[0].kwargs["cursor_capture"] is False
