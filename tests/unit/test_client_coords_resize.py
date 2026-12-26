"""客户区闭环 resize 与逻辑坐标归一化测试。"""

from unittest.mock import MagicMock

import numpy as np
import pytest

import GameBot.runner.driver.window_geometry as window_geometry
from GameBot.runner.driver.client_coords import (
    clear_client_coords_for_test,
    logical_client_size,
    register_client_coords,
    scale_point_to_physical,
)
from GameBot.runner.driver.input import InputMixin
from GameBot.runner.driver.wgc_capture import WgcCapture

pytestmark = [pytest.mark.unit]

LOGICAL = (1902, 1033)
PHYSICAL = (1910, 1041)


@pytest.fixture(autouse=True)
def clean_client_coords():
    clear_client_coords_for_test()
    yield
    clear_client_coords_for_test()


def _geometry(hwnd, outer, client):
    return {
        "hwnd": hwnd,
        "window_rect": (0, 0, outer[0], outer[1]),
        "outer_size": outer,
        "client_origin": (0, 0),
        "client_size": client,
        "zoomed": False,
        "iconic": False,
        "style": 0,
        "exstyle": 0,
        "dpi": 96,
    }


class FakeInput(InputMixin):
    def __init__(self):
        self.calls = []
        self._current_bind_hwnd = 0

    def _com_call(self, name, *args):
        self.calls.append((name, *args))
        return 1


class TestClientCoords:
    def test_unregistered_point_is_unchanged(self):
        assert scale_point_to_physical(123, 100, 200) == (100, 200)

    def test_registered_point_scales_to_physical_client(self):
        register_client_coords(123, LOGICAL, PHYSICAL)

        assert scale_point_to_physical(123, 0, 0) == (0, 0)
        assert scale_point_to_physical(123, LOGICAL[0] - 1, LOGICAL[1] - 1) == (
            PHYSICAL[0] - 1,
            PHYSICAL[1] - 1,
        )

    def test_move_to_scales_only_registered_bound_window(self):
        register_client_coords(123, LOGICAL, PHYSICAL)
        dm = FakeInput()
        dm._current_bind_hwnd = 123

        dm.move_to(LOGICAL[0] - 1, LOGICAL[1] - 1)

        assert dm.calls == [("MoveTo", PHYSICAL[0] - 1, PHYSICAL[1] - 1)]

    def test_move_to_unregistered_window_is_unchanged(self):
        dm = FakeInput()
        dm._current_bind_hwnd = 456

        dm.move_to(100, 200)

        assert dm.calls == [("MoveTo", 100, 200)]


class TestClosedLoopResize:
    def test_closed_loop_corrects_outer_size_from_actual_error(self, monkeypatch):
        geos = [
            _geometry(123, (1920, 1080), PHYSICAL),
            _geometry(123, (1912, 1072), LOGICAL),
        ]
        resized = []
        monkeypatch.setattr(window_geometry, "get_window_geometry", lambda hwnd: geos.pop(0))
        monkeypatch.setattr(window_geometry, "set_window_outer_size", lambda hwnd, w, h: resized.append((w, h)))
        monkeypatch.setattr(window_geometry.time, "sleep", lambda seconds: None)

        success, final_geo, attempts = window_geometry.resize_client_closed_loop(
            123, *LOGICAL, max_attempts=4, settle_delay=0
        )

        assert success is True
        assert resized == [(1912, 1072)]
        assert final_geo["client_size"] == LOGICAL
        assert attempts[0]["before_client"] == PHYSICAL
        assert attempts[0]["after_client"] == LOGICAL

    def test_closed_loop_returns_failure_after_max_attempts(self, monkeypatch):
        geo = _geometry(123, (1920, 1080), PHYSICAL)
        monkeypatch.setattr(window_geometry, "get_window_geometry", lambda hwnd: geo)
        monkeypatch.setattr(window_geometry, "set_window_outer_size", lambda hwnd, w, h: None)
        monkeypatch.setattr(window_geometry.time, "sleep", lambda seconds: None)

        success, final_geo, attempts = window_geometry.resize_client_closed_loop(
            123, *LOGICAL, max_attempts=3, settle_delay=0
        )

        assert success is False
        assert final_geo["client_size"] == PHYSICAL
        assert len(attempts) == 3


class TestWgcNormalization:
    def _cap(self, frame_shape=(1041, 1910, 4), client=PHYSICAL):
        cap = WgcCapture.__new__(WgcCapture)
        cap._hwnd = 123
        frame = np.zeros(frame_shape, dtype=np.uint8)
        cap.latest_frame = lambda: frame
        cap._client_offset = lambda current_frame: ((0, 0), client)
        return cap

    def test_grab_client_returns_logical_size_when_normalized(self):
        register_client_coords(123, LOGICAL, PHYSICAL)
        cap = self._cap()

        img = cap.grab_client((100, 100, 500, 400))
        full = cap.grab_client((0, 0, *LOGICAL))

        assert img.shape == (300, 400, 4)
        assert full.shape == (LOGICAL[1], LOGICAL[0], 4)

    def test_grab_client_without_registration_keeps_physical_semantics(self):
        cap = self._cap()

        img = cap.grab_client((100, 100, 500, 400))

        assert img.shape == (300, 400, 4)

    def test_client_size_returns_logical_size_when_normalized(self):
        register_client_coords(123, LOGICAL, PHYSICAL)
        cap = self._cap()

        assert cap.client_size() == LOGICAL


class TestWindowManagerFallback:
    def _war3(self):
        from GameBot.runner.business.base import Base
        from GameBot.runner.business.war3.window_manager import WindowManagerMixin

        class FakeWar3(Base, WindowManagerMixin):
            pass

        war3 = FakeWar3.__new__(FakeWar3)
        war3.dm = MagicMock()
        war3.war3_cfg = {"client_size": list(LOGICAL), "client_resize": {"policy": "resize_then_scale"}}
        return war3

    def test_resize_failure_registers_coordinate_normalization(self, monkeypatch):
        war3 = self._war3()
        war3.dm.get_client_rect.return_value = (0, 0, PHYSICAL[0], PHYSICAL[1])
        monkeypatch.setattr(
            "GameBot.runner.business.war3.window_manager.resize_client_closed_loop",
            lambda *args, **kwargs: (False, _geometry(123, (1920, 1080), PHYSICAL), []),
        )
        monkeypatch.setattr(
            "GameBot.runner.business.war3.window_manager.get_window_geometry",
            lambda hwnd: _geometry(hwnd, (1920, 1080), PHYSICAL),
        )

        war3.set_client_size(123)

        assert logical_client_size(123) == LOGICAL
        war3.dm.set_client_size.assert_called_once_with(123, *LOGICAL)

    def test_large_size_error_does_not_register_normalization(self, monkeypatch):
        war3 = self._war3()
        oversized = (2560, 1440)
        war3.dm.get_client_rect.return_value = (0, 0, *oversized)
        monkeypatch.setattr(
            "GameBot.runner.business.war3.window_manager.resize_client_closed_loop",
            lambda *args, **kwargs: (False, _geometry(123, (2568, 1448), oversized), []),
        )
        monkeypatch.setattr(
            "GameBot.runner.business.war3.window_manager.get_window_geometry",
            lambda hwnd: _geometry(hwnd, (2568, 1448), oversized),
        )

        war3.set_client_size(123)

        assert logical_client_size(123) is None

    def test_resize_only_policy_does_not_register_normalization(self, monkeypatch):
        war3 = self._war3()
        war3.war3_cfg["client_resize"]["policy"] = "resize_only"
        war3.dm.get_client_rect.return_value = (0, 0, PHYSICAL[0], PHYSICAL[1])
        monkeypatch.setattr(
            "GameBot.runner.business.war3.window_manager.resize_client_closed_loop",
            lambda *args, **kwargs: (False, _geometry(123, (1920, 1080), PHYSICAL), []),
        )
        monkeypatch.setattr(
            "GameBot.runner.business.war3.window_manager.get_window_geometry",
            lambda hwnd: _geometry(hwnd, (1920, 1080), PHYSICAL),
        )

        war3.set_client_size(123)

        assert logical_client_size(123) is None

    def test_aligned_window_skips_resize_and_unregisters(self):
        war3 = self._war3()
        register_client_coords(123, LOGICAL, PHYSICAL)
        war3.dm.get_client_rect.return_value = (0, 0, LOGICAL[0], LOGICAL[1])

        war3.set_client_size(123)

        war3.dm.set_client_size.assert_not_called()
        assert logical_client_size(123) is None
