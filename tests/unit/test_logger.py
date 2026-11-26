"""logger 模块单元测试 — 覆盖 get_logger 和 setup_log_file。"""

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, call, patch

import pytest

pytestmark = [pytest.mark.unit]


def _logger_module():
    return sys.modules["GameBot.utils.logger"]


def _reset_file_sinks(module):
    """测试用：直接重置模块内文件 sink 状态（不触碰真实 loguru sink）。"""
    module._default_file_sinks = [11, 12]
    module._script_file_sinks = []
    module._current_script_name = None


class TestGetLogger(unittest.TestCase):
    """测试 get_logger 函数。"""

    def test_get_logger_without_name(self):
        """不传 name 时应返回全局 logger 实例。"""
        from GameBot.utils.logger import get_logger, logger

        result = get_logger()
        self.assertIs(result, logger)

    def test_get_logger_with_name(self):
        """传 name 时应返回绑定了 name 的 logger。"""
        from GameBot.utils.logger import get_logger, logger

        result = get_logger("MyModule")
        # loguru 的 bind 返回一个新的 logger 实例，不是同一个对象
        self.assertIsNot(result, logger)

    def test_get_logger_with_empty_name(self):
        """传空字符串 name 时不应崩溃。"""
        from GameBot.utils.logger import get_logger

        self.assertIsNotNone(get_logger(""))


class TestSetupLogFile(unittest.TestCase):
    """测试 setup_log_file 的 sink 替换与幂等行为。"""

    def setUp(self):
        self.module = _logger_module()
        self._saved = (
            list(self.module._default_file_sinks),
            list(self.module._script_file_sinks),
            self.module._current_script_name,
        )
        _reset_file_sinks(self.module)

    def tearDown(self):
        self.module._default_file_sinks, self.module._script_file_sinks, self.module._current_script_name = self._saved

    def test_setup_log_file_removes_default_sinks(self):
        """setup_log_file 应移除默认 file sink，并记录新的脚本 sink。"""
        with patch.object(self.module, "logger") as mock_logger:
            mock_logger.add = MagicMock(side_effect=[101, 102])
            self.module.setup_log_file("test_script")

        self.assertEqual(self.module._default_file_sinks, [])
        self.assertEqual(self.module._script_file_sinks, [101, 102])
        self.assertEqual(self.module._current_script_name, "test_script")
        self.assertEqual(mock_logger.remove.call_count, 2)

    def test_setup_log_file_is_idempotent_for_same_name(self):
        """同名重复调用不应重复添加 sink（EXE 选择配置与任务入口会各调用一次）。"""
        with patch.object(self.module, "logger") as mock_logger:
            mock_logger.add = MagicMock(side_effect=[101, 102])
            self.module.setup_log_file("多局无尽")
            self.module.setup_log_file("多局无尽")

        self.assertEqual(mock_logger.add.call_count, 2)
        self.assertEqual(self.module._script_file_sinks, [101, 102])

    def test_setup_log_file_replaces_old_script_sinks_when_name_changes(self):
        """脚本名变化时移除旧脚本 sink，避免同时写两个任务日志。"""
        with patch.object(self.module, "logger") as mock_logger:
            mock_logger.add = MagicMock(side_effect=[101, 102, 201, 202])
            self.module.setup_log_file("多局无尽")
            self.module.setup_log_file("多局无尽-玩家A")

        self.assertEqual(self.module._script_file_sinks, [201, 202])
        self.assertIn(call(101), mock_logger.remove.call_args_list)
        self.assertIn(call(102), mock_logger.remove.call_args_list)

    def test_script_file_sinks_are_created_immediately(self):
        """任务确认后应立即创建主日志/错误日志，保持每个任务两个文件的预期。"""
        with patch.object(self.module, "logger") as mock_logger:
            mock_logger.add = MagicMock(side_effect=[101, 102])
            self.module.setup_log_file("多局无尽")

        for add_call in mock_logger.add.call_args_list:
            self.assertNotIn("delay", add_call.kwargs)

    def test_script_log_files_are_migrated_when_title_changes(self):
        """动态标题变化时迁移启动期日志，不留下旧的额外套件。"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            today = dt.date.today().strftime("%Y-%m-%d")
            old_file = tmp_path / f"{today}_刷装备.log"
            new_file = tmp_path / f"{today}_刷装备（方案A）.log"
            old_file.write_text("启动期日志\n", encoding="utf-8")
            self.module._current_script_name = "刷装备"

            with patch.object(self.module, "log_dir", tmp_path), patch.object(self.module, "logger") as mock_logger:
                mock_logger.add = MagicMock(side_effect=[201, 202])
                self.module.setup_log_file("刷装备（方案A）")

            self.assertFalse(old_file.exists())
            self.assertEqual(new_file.read_text(encoding="utf-8"), "启动期日志\n")


if __name__ == "__main__":
    unittest.main()
