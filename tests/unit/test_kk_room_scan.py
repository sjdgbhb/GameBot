"""KK 房间候选扫描与临时 WGC 会话单元测试。"""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from GameBot.runner.business.kk import KKBusiness

pytestmark = [pytest.mark.unit]


def _kk_cfg():
    return {
        "window_class": "Qt5152QWindowIcon",
        "window_title": "KK官方对战平台",
        "min_business_window_size": [200, 200],
        "room": {
            "room_id_ocr_area_coords": [1, 1, 20, 20],
            "candidate_stable_wait": 0.5,
        },
    }


def test_kk_ocr_uses_temporary_wgc_session():
    """KK 一次性 OCR 使用 acquire/release，不创建常驻会话。"""
    kk = KKBusiness(MagicMock(), {})
    cap = MagicMock()
    cap.grab_client_rgb.return_value = np.zeros((2, 2, 3), dtype=np.uint8)
    inference = MagicMock()
    inference.ocr_lines_from_array.return_value = []

    with patch("GameBot.runner.business.base.WgcCapture") as wgc, patch(
        "GameBot.runner.business.base.get_inference_client", return_value=inference
    ):
        wgc.acquire.return_value = cap
        result = kk.ocr_kk_lines(123, {"area_coords": [0, 0, 2, 2]})

    assert result == []
    wgc.acquire.assert_called_once_with(123)
    wgc.for_hwnd.assert_not_called()
    cap.release.assert_called_once_with()


def test_find_room_window_stops_after_first_room():
    """懒扫描命中第一个房间后，不继续 OCR 后续候选。"""
    kk = KKBusiness(MagicMock(), _kk_cfg())
    dm = MagicMock()
    candidates = [{"hwnd": 101, "rect": (0, 0, 0, 0)}, {"hwnd": 102, "rect": (0, 0, 0, 0)}]
    dm.find_windows.return_value = candidates

    with patch.object(kk, "_stable_window_candidates", return_value=candidates), patch.object(
        kk, "_check_room_window", side_effect=[True, True]
    ) as check:
        result = kk._find_room_window(dm, owner_pid=123)

    assert result == 101
    check.assert_called_once_with(dm, 101)


def test_stable_candidates_filter_transient_hwnd():
    """二次枚举中消失的候选不会进入 OCR/WGC 阶段。"""
    kk = KKBusiness(MagicMock(), _kk_cfg())
    dm = MagicMock()
    first = [
        {"hwnd": 101, "rect": (0, 0, 0, 0)},
        {"hwnd": 102, "rect": (0, 0, 0, 0)},
        {"hwnd": 103, "rect": (0, 0, 0, 0)},
    ]
    dm.find_windows.return_value = first[:2]

    def valid_info(hwnd):
        return {
            "hwnd": hwnd,
            "exists": True,
            "visible": True,
            "iconic": False,
            "class": "Qt5152QWindowIcon",
            "title": "KK官方对战平台",
            "client_size": (800, 600),
            "pid": 123,
        }

    with patch("GameBot.runner.business.kk.room_manager.time.sleep") as sleep, patch(
        "GameBot.runner.business.kk.room_manager.win32_window_info", side_effect=valid_info
    ):
        stable = kk._stable_window_candidates(dm, first, 123)

    sleep.assert_called_once_with(0.5)
    assert [w["hwnd"] for w in stable] == [101, 102]


def test_candidate_reject_reason_filters_bad_win32_state():
    """真实 Win32 状态异常时候选被过滤。"""
    kk = KKBusiness(MagicMock(), _kk_cfg())
    base_info = {
        "hwnd": 101,
        "exists": True,
        "visible": True,
        "iconic": False,
        "class": "Qt5152QWindowIcon",
        "title": "KK官方对战平台",
        "client_size": (800, 600),
        "pid": 123,
    }

    with patch("GameBot.runner.business.kk.room_manager.win32_window_info", return_value=base_info):
        assert kk._candidate_reject_reason(101, 123) == ""

    bad_info = dict(base_info, visible=False)
    with patch("GameBot.runner.business.kk.room_manager.win32_window_info", return_value=bad_info):
        assert kk._candidate_reject_reason(101, 123) == "窗口不可见"
