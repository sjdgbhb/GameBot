"""圣骑士风龙开 Boss 流程的纯逻辑测试。"""

import unittest
from unittest.mock import PropertyMock, patch

from GameBot.runner.tasks.war3.jiubing2.wind_dragon.paladin_wind_dragon import PaladinWindDragonTask


class TestOpenBossAlreadyStarted(unittest.TestCase):
    def test_boss_battle_text_enters_casting_without_waiting_for_rift_timeout(self):
        """屏幕已有 Boss 战文本时，不再继续找裂隙，直接返回进入自动施法。"""
        task = object.__new__(PaladinWindDragonTask)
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
            "_npc",
            new_callable=PropertyMock,
            return_value={"boss_rift_coords": [0, 0, 10, 10]},
        ):
            task._open_boss()

        self.assertEqual(find_calls, [])


if __name__ == "__main__":
    unittest.main()
