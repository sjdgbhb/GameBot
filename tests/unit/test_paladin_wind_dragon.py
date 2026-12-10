"""圣骑士风龙开 Boss 流程的纯逻辑测试。"""

import unittest
from unittest.mock import PropertyMock, patch

from GameBot.runner.tasks.war3.jiubing2.wind_dragon.paladin_wind_dragon import (
    PaladinWindDragonTask,
    derive_rift_region,
)


class TestOpenBossAlreadyStarted(unittest.TestCase):
    def test_boss_battle_text_enters_casting_without_waiting_for_rift_timeout(self):
        """屏幕已有 Boss 战文本时，不再继续找裂隙，直接返回进入自动施法。"""
        task = object.__new__(PaladinWindDragonTask)
        task.full_cfg = {"war3": {"jiubing2": {"boss_rift": {"search_half": [8, 8]}}}}
        task.boss_open_timeout = 10
        task.boss_reopen_timeout = 10
        task.boss_alive_text = "风神的幻影"
        task.boss_alive_interval = 1.0
        task.poll_interval = 0.2
        task.rift_click_wait = 1.0
        task._boss_alive = lambda: True
        task._interruptible_wait = lambda seconds: None

        find_calls = []
        task._find_rift = lambda: find_calls.append(1) or None

        with patch.object(
            PaladinWindDragonTask,
            "_rift",
            new_callable=PropertyMock,
            return_value={"coords": [984, 374]},
        ):
            task._open_boss()

        self.assertEqual(find_calls, [])

    def test_rift_region_derives_from_rift_coords(self):
        """裂隙检测区域由锚点坐标加 search_half 推导，不再单独配置区域。"""
        self.assertEqual(derive_rift_region([984, 374], [8, 8]), [976, 366, 992, 382])


if __name__ == "__main__":
    unittest.main()
