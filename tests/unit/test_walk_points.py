"""InputController.walk_points 单元测试 — mock dm 验证调用顺序与参数。"""

from unittest.mock import MagicMock, call

import pytest

from GameBot.runner.business.war3.input_controller import InputControllerMixin
from GameBot.runner.business.war3.jiubing2.entity_registry import RoutePoint

pytestmark = [pytest.mark.unit]


class _Ctl(InputControllerMixin):
    def __init__(self):
        self.dm = MagicMock()
        self.war3_cfg = {"key_time": 0, "general_time": 0}


def test_walk_then_teleport_order_and_args():
    ctl = _Ctl()
    points = [
        RoutePoint("walk", {"mini_coords": [1, 2], "coords": [3, 4], "walk_mode": 2, "time": 0}),
        RoutePoint(
            "teleport", {"trigger": "click", "mini_coords": [5, 6], "coords": [7, 8], "walk_mode": 0, "time": 0}
        ),
    ]
    ctl.walk_points(points)
    assert ctl.dm.mock_calls == [
        # walk：F1 选英雄（ensure 在切视角前，避免 F1 居中镜头打乱屏幕坐标）→ 小地图切视角 → M + 左键移动
        call.key_press_char("F1"),
        call.move_to(1, 2),
        call.left_click(),
        call.move_to(3, 4),
        call.key_press_char("M"),
        call.left_click(),
        # M+左键 confirm 已标脏（M 键丢失时该点击是普通模式）：teleport 段前重按 F1
        call.key_press_char("F1"),
        # teleport：小地图切视角 → 右键移动（walk_mode=0，右键不标脏）→ trigger=click 右键物体（TTL 内免重按）
        call.move_to(5, 6),
        call.left_click(),
        call.move_to(7, 8),
        call.right_click(),
        call.move_to(7, 8),
        call.right_click(),
    ]


def test_click_teleport_uses_approach_before_clicking_target():
    """click 传送边有接近点时：先走到附近点，再右键传送门本体。"""
    ctl = _Ctl()
    ctl.go_through_teleport(
        {
            "trigger": "click",
            "mini_coords": [214, 904],
            "coords": [993, 451],
            "approach_mini_coords": [333, 872],
            "approach_coords": [1130, 407],
            "walk_mode": 2,
            "time": 0,
        }
    )
    assert ctl.dm.mock_calls == [
        # 先 F1 选英雄 → 用接近点切视角 → M + 左键走到传送门附近
        call.key_press_char("F1"),
        call.move_to(333, 872),
        call.left_click(),
        call.move_to(1130, 407),
        call.key_press_char("M"),
        call.left_click(),
        # M+左键 confirm 已标脏：右键传送门本体前重新确保选中（单击 F1 不居中，无需恢复镜头）
        call.key_press_char("F1"),
        call.move_to(993, 451),
        call.right_click(),
    ]


def test_right_click_move_keeps_selection_ledger_fresh():
    """右键移动（mode 0）不涉左键、不标脏：连续右键移动序列只在首次按一次 F1；不绑定窗口。"""
    ctl = _Ctl()
    ctl.walk_points(
        [
            RoutePoint("walk", {"mini_coords": [1, 2], "coords": [3, 4], "walk_mode": 0, "time": 0}),
            RoutePoint("walk", {"mini_coords": [5, 6], "coords": [7, 8], "walk_mode": 0, "time": 0}),
        ]
    )
    f1_presses = [c for c in ctl.dm.mock_calls if c == call.key_press_char("F1")]
    assert len(f1_presses) == 1
    ctl.dm.bind_window.assert_not_called()


def test_walk_passes_fields_without_defaults():
    ctl = _Ctl()
    ctl.move_to_minimap_point = MagicMock()
    ctl.go_through_teleport = MagicMock()
    stop = MagicMock()
    tp = {"trigger": "walk", "mini_coords": [9, 9], "coords": [8, 8], "walk_mode": 1, "time": 7}
    ctl.walk_points(
        [
            RoutePoint("walk", {"mini_coords": [1, 2], "coords": [3, 4], "walk_mode": 2, "time": 15}),
            RoutePoint("teleport", tp),
        ],
        stop,
    )
    ctl.move_to_minimap_point.assert_called_once_with([1, 2], [3, 4], 2, 15, stop)
    ctl.go_through_teleport.assert_called_once_with(tp, stop)


def test_walk_missing_field_raises():
    """字段完整性由注册表保证；缺字段直接 KeyError，不静默补默认值。"""
    ctl = _Ctl()
    with pytest.raises(KeyError):
        ctl.walk_points([RoutePoint("walk", {"mini_coords": [1, 2], "coords": [3, 4], "walk_mode": 2})])
