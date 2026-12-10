"""输入层英雄选中收口（ensure_hero_selected）单元测试。

覆盖 war3 特性固化：英雄指令原语内部自动确保英雄选中，
调用方不需要也不应该自行补 F1。
"""

import threading
from unittest.mock import MagicMock

import pytest

pytestmark = [pytest.mark.unit]

from GameBot.runner.business.war3.input_controller import InputControllerMixin


def _make_ctrl(ttl: float = 30.0):
    ctrl = InputControllerMixin()
    ctrl.dm = MagicMock()
    ctrl.war3_cfg = {"general_time": 0.01, "key_time": 0.01, "hero_select_ttl": ttl}
    return ctrl


def test_ensure_first_call_presses_f1():
    ctrl = _make_ctrl()
    ctrl.ensure_hero_selected()
    ctrl.dm.key_press_char.assert_called_once_with("F1")


def test_ensure_skips_within_ttl():
    ctrl = _make_ctrl()
    ctrl.ensure_hero_selected()
    ctrl.dm.reset_mock()
    ctrl.ensure_hero_selected()
    ctrl.dm.key_press_char.assert_not_called()


def test_ensure_represses_after_mark_dirty():
    ctrl = _make_ctrl()
    ctrl.ensure_hero_selected()
    ctrl.dm.reset_mock()
    ctrl.mark_hero_selection_dirty()
    ctrl.ensure_hero_selected()
    ctrl.dm.key_press_char.assert_called_once_with("F1")


def test_ensure_represses_after_ttl_expiry():
    ctrl = _make_ctrl(ttl=0.0)
    ctrl.ensure_hero_selected()
    ctrl.dm.reset_mock()
    ctrl.ensure_hero_selected()
    ctrl.dm.key_press_char.assert_called_once_with("F1")


def test_center_hero_marks_selected_so_ensure_skips():
    ctrl = _make_ctrl()
    ctrl.center_hero()
    ctrl.dm.reset_mock()
    ctrl.ensure_hero_selected()
    ctrl.dm.key_press_char.assert_not_called()


def test_box_selection_marks_dirty():
    ctrl = _make_ctrl()
    ctrl.ensure_hero_selected()
    ctrl.dm.reset_mock()
    ctrl.box_selection([0, 0, 10, 10], duration_time=0.0)
    ctrl.ensure_hero_selected()
    ctrl.dm.key_press_char.assert_called_with("F1")


def test_click_target_ensures_selection_before_clicking():
    ctrl = _make_ctrl()
    ctrl.ensure_hero_selected()
    ctrl.dm.reset_mock()
    ctrl.mark_hero_selection_dirty()
    ctrl._click_target([100, 100], mode=0, stop_event=threading.Event())
    presses = [c.args[0] for c in ctrl.dm.key_press_char.call_args_list]
    assert presses[0] == "F1"
    ctrl.dm.right_click.assert_called()


def test_use_inventory_item_ensures_selection_before_hotkey():
    ctrl = _make_ctrl()
    ctrl.use_inventory_item("4", stop_event=threading.Event())
    presses = [c.args[0] for c in ctrl.dm.key_press_char.call_args_list]
    assert presses == ["F1", "4"]
