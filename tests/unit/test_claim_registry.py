"""ClaimRegistry 共享认领注册表测试。

覆盖（任务 1.1–1.4）：
- 1.1: 空文件初始化、损坏文件按空表处理告警、并发写不丢数据
- 1.2: 实例注册/重复 target_player 拒绝/死 PID 不阻塞
- 1.3: kk_owner 写入/命中/进程存活校验/PID 复用失效
- 1.4: windows 记录 kind:hwnd→kk_pid，IsWindow 失效清条目、归属复核不一致清除

所有 Win32 依赖（pid_alive/process_start_time/window_pid/parent_pid/is_window）
均 patch 模块级函数，不触碰真实进程/窗口。
"""

import json
import os
import tempfile
import threading
import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

pytestmark = [pytest.mark.unit]

_MOD = "GameBot.runner.driver.claim_registry"


@contextmanager
def _patches(**kw):
    """patch claim_registry 模块级 win32 函数：callable 值作 side_effect，其余作 return_value。"""
    with ExitStack() as stack:
        for name, val in kw.items():
            if callable(val):
                stack.enter_context(patch(f"{_MOD}.{name}", side_effect=val))
            else:
                stack.enter_context(patch(f"{_MOD}.{name}", return_value=val))
        yield


def _reg_in(td: str):
    from GameBot.runner.driver.claim_registry import ClaimRegistry

    return ClaimRegistry(path=str(Path(td) / "claim_registry.json"))


class TestRegistryFileIO(unittest.TestCase):
    """1.1 注册表文件读写。"""

    def test_empty_file_initialization(self):
        """文件不存在时读为空注册表，首次写入正常落盘（目录自动创建）。"""
        with tempfile.TemporaryDirectory() as td:
            reg = _reg_in(os.path.join(td, "sub"))
            with _patches(pid_alive=False):
                self.assertEqual(reg.alive_instances(), [])
            data = {"instances": {"1": {"player": "A"}}, "kk_owner": {}, "windows": {}}
            reg._save(data)
            self.assertEqual(json.loads(reg.path.read_text(encoding="utf-8")), data)

    def test_corrupted_registry_treated_as_empty(self):
        """损坏 JSON 按空表处理并告警，不抛异常。"""
        with tempfile.TemporaryDirectory() as td:
            reg = _reg_in(td)
            reg.path.write_text("{not valid json!!!", encoding="utf-8")
            # loguru logger 不走 logging，验证返回空表且不抛异常即可
            data = reg._load()
            self.assertEqual(data, {"instances": {}, "kk_owner": {}, "windows": {}})

    def test_concurrent_writes_no_lost_update(self):
        """并发读-改-写在互斥锁内执行，8 线程各写一条实例不丢数据。"""
        with tempfile.TemporaryDirectory() as td:
            reg = _reg_in(td)
            errors = []

            def worker(i):
                try:
                    with reg._locked():
                        data = reg._load()
                        data["instances"][str(1000 + i)] = {"player": f"P{i}"}
                        reg._save(data)
                except Exception as e:  # noqa: BLE001
                    errors.append(e)

            threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            self.assertEqual(errors, [])
            data = json.loads(reg.path.read_text(encoding="utf-8"))
            self.assertEqual(len(data["instances"]), 8)


class TestCachePathAndClear:
    """认领缓存路径隔离与清理。"""

    def test_default_registry_path_isolated_in_cache_dir(self, tmp_path, monkeypatch):
        """默认缓存放 cache 子目录，不与用户配置数据库同级。"""
        from GameBot.config.store.db import db_path
        from GameBot.runner.driver.claim_registry import default_registry_path, legacy_registry_path

        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        registry = Path(default_registry_path())
        legacy = Path(legacy_registry_path())
        database = db_path()
        assert registry == tmp_path / "GameBot" / "cache" / "claim_registry.json"
        assert legacy == tmp_path / "GameBot" / "claim_registry.json"
        assert database == tmp_path / "GameBot" / "db" / "user_config.db"
        assert registry.parent != database.parent

    def test_clear_claim_cache_deletes_only_claim_files(self, tmp_path, monkeypatch):
        """清理当前/旧版注册表与临时文件；用户数据库和无关文件保留。"""
        from GameBot.runner.driver.claim_registry import clear_claim_cache, default_registry_path, legacy_registry_path

        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        current = Path(default_registry_path())
        legacy = Path(legacy_registry_path())
        current.parent.mkdir(parents=True)
        current.write_text("{}", encoding="utf-8")
        current_tmp = current.parent / "claim_registry_abcd.tmp"
        current_tmp.write_text("tmp", encoding="utf-8")
        legacy.write_text("{}", encoding="utf-8")
        legacy_tmp = legacy.parent / "claim_registry_legacy.tmp"
        legacy_tmp.write_text("tmp", encoding="utf-8")
        database = legacy.parent / "db" / "user_config.db"
        database.parent.mkdir(parents=True)
        database.write_text("db", encoding="utf-8")
        unrelated = legacy.parent / "other.json"
        unrelated.write_text("keep", encoding="utf-8")

        deleted = clear_claim_cache()

        assert len(deleted) == 4
        assert not current.exists()
        assert not current_tmp.exists()
        assert not legacy.exists()
        assert not legacy_tmp.exists()
        assert database.exists()
        assert unrelated.exists()

    def test_clear_claim_cache_custom_path(self, tmp_path, monkeypatch):
        """追加自定义注册表路径时也清理对应文件，并与默认路径去重。"""
        from GameBot.runner.driver.claim_registry import clear_claim_cache, default_registry_path

        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
        custom = tmp_path / "custom" / "claim_registry.json"
        custom.parent.mkdir(parents=True)
        custom.write_text("{}", encoding="utf-8")
        deleted = clear_claim_cache([custom, custom, default_registry_path()])
        assert str(custom) in deleted
        assert not custom.exists()

    def test_clear_claim_cache_rejects_non_registry_filename(self, tmp_path, monkeypatch):
        """防误删：自定义路径文件名不是 claim_registry.json 时拒绝清理。"""
        from GameBot.runner.driver.claim_registry import clear_claim_cache
        from GameBot.utils import ClaimError

        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
        database = tmp_path / "user_config.db"
        database.write_text("db", encoding="utf-8")
        with pytest.raises(ClaimError, match="claim_registry.json"):
            clear_claim_cache([database])
        assert database.exists()


class TestPidAlive(unittest.TestCase):
    """pid_alive 进程存活判定（含僵尸对象边界）。"""

    def _fake_kernel32(self, open_handle: int, exit_code: int):
        """伪造 kernel32：OpenProcess 返回 open_handle；GetExitCodeProcess 写 exit_code。"""
        import ctypes

        fake = MagicMock()
        fake.OpenProcess.return_value = open_handle

        def _get_exit_code(handle, p_code):
            ctypes.cast(p_code, ctypes.POINTER(ctypes.wintypes.DWORD)).contents.value = exit_code
            return 1

        fake.GetExitCodeProcess.side_effect = _get_exit_code
        return fake

    def test_live_process(self):
        """STILL_ACTIVE(259) → 存活。"""
        from GameBot.runner.driver.claim_registry import pid_alive

        fake = self._fake_kernel32(1234, 259)
        with patch(f"{_MOD}._kernel32", fake):
            self.assertTrue(pid_alive(4452))

    def test_zombie_process_rejected(self):
        """OpenProcess 成功但已终止（退出码非 STILL_ACTIVE，有句柄引用的僵尸对象）→ 判死。"""
        from GameBot.runner.driver.claim_registry import pid_alive

        fake = self._fake_kernel32(1234, 1)
        with patch(f"{_MOD}._kernel32", fake):
            self.assertFalse(pid_alive(4452))

    def test_openprocess_failure(self):
        """OpenProcess 失败（进程对象已消失）→ 判死。"""
        from GameBot.runner.driver.claim_registry import pid_alive

        fake = self._fake_kernel32(0, 0)
        with patch(f"{_MOD}._kernel32", fake):
            self.assertFalse(pid_alive(4452))
            self.assertFalse(pid_alive(0))


class TestInstanceRegistration(unittest.TestCase):
    """1.2 实例注册。"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.reg = _reg_in(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_register_instance_writes_record(self):
        with _patches(pid_alive=True):
            self.reg.register_instance("玩家A", "endless")
            data = json.loads(self.reg.path.read_text(encoding="utf-8"))
        entry = data["instances"][str(os.getpid())]
        self.assertEqual(entry["player"], "玩家A")
        self.assertEqual(entry["task"], "endless")
        self.assertIn("registered_at", entry)
        self.assertIn("start_time", entry)

    def test_duplicate_live_player_rejected(self):
        """非空 target_player 已被存活实例注册时抛 ClaimError。"""
        from GameBot.utils import ClaimError

        other_pid = 999999
        with _patches(pid_alive=True):
            self.reg.register_instance("玩家A")
            # 模拟另一进程已注册同玩家
            with self.reg._locked():
                data = self.reg._load()
                data["instances"][str(other_pid)] = {"player": "玩家A", "task": "", "registered_at": 0}
                self.reg._save(data)
            with self.assertRaises(ClaimError):
                self.reg.register_instance("玩家A")

    def test_dead_pid_does_not_block_registration(self):
        """原实例 PID 已死时同玩家可重新注册，且死实例被剪枝。"""
        other_pid = 999999
        with self.reg._locked():
            data = self.reg._load()
            data["instances"][str(other_pid)] = {"player": "玩家A", "task": "", "registered_at": 0}
            self.reg._save(data)
        # other_pid 已死，本进程存活
        with _patches(pid_alive=lambda p: p != other_pid):
            self.reg.register_instance("玩家A")  # 不抛
            instances = self.reg.alive_instances()
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0]["player"], "玩家A")

    def test_reused_pid_does_not_block_registration(self):
        """旧实例 PID 被新进程复用（start_time 不一致）时按死实例剪枝，不阻塞注册。"""
        other_pid = 999999
        with self.reg._locked():
            data = self.reg._load()
            data["instances"][str(other_pid)] = {"player": "玩家A", "task": "", "start_time": 111, "registered_at": 0}
            self.reg._save(data)
        # 同 PID 被复用：进程存活但启动时间已变
        with _patches(pid_alive=True, process_start_time=lambda p: 222 if p == other_pid else 333):
            self.reg.register_instance("玩家A")  # 不抛
            instances = self.reg.alive_instances()
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0]["player"], "玩家A")

    def test_legacy_entry_reused_pid_pruned(self):
        """旧版条目（无 start_time）：进程启动晚于 registered_at 判定 PID 复用并剪枝。"""
        other_pid = 999999
        registered_at = 1793068000.0
        # 复用进程在登记 1 小时后才启动（FILETIME）
        reuse_start = int((registered_at + 3600 + 11644473600) * 10_000_000)
        with self.reg._locked():
            data = self.reg._load()
            data["instances"][str(other_pid)] = {"player": "玩家A", "task": "", "registered_at": registered_at}
            self.reg._save(data)
        with _patches(pid_alive=True, process_start_time=reuse_start):
            self.reg.register_instance("玩家A")  # 不抛
            instances = self.reg.alive_instances()
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0]["player"], "玩家A")

    def test_legacy_entry_same_process_blocks(self):
        """旧版条目：进程启动早于 registered_at 视为同一进程，仍阻塞重复注册。"""
        from GameBot.utils import ClaimError

        other_pid = 999999
        registered_at = 1793068000.0
        real_start = int((registered_at - 10 + 11644473600) * 10_000_000)  # 登记前 10s 启动
        with self.reg._locked():
            data = self.reg._load()
            data["instances"][str(other_pid)] = {"player": "玩家A", "task": "", "registered_at": registered_at}
            self.reg._save(data)
        with _patches(pid_alive=True, process_start_time=real_start):
            with self.assertRaises(ClaimError):
                self.reg.register_instance("玩家A")

    def test_empty_player_no_conflict(self):
        """空 target_player 实例不冲突。"""
        with _patches(pid_alive=True):
            self.reg.register_instance("")
            with self.reg._locked():
                data = self.reg._load()
                data["instances"]["999999"] = {"player": "", "task": "", "registered_at": 0}
                self.reg._save(data)
            self.reg.register_instance("")  # 不抛


class TestKkOwnerMapping(unittest.TestCase):
    """1.3 kk_pid → player 映射。"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.reg = _reg_in(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_write_and_hit(self):
        """写入后可双向查询：kk_pid_of / player_of_kk_pid。"""
        with _patches(pid_alive=True, process_start_time=12345):
            self.reg.set_kk_owner(4567, "善木木")
            self.assertEqual(self.reg.player_of_kk_pid(4567), "善木木")
            self.assertEqual(self.reg.kk_pid_of("善木木"), 4567)

    def test_dead_pid_invalidates_entry(self):
        """kk_pid 对应进程已死时映射失效并清理。"""
        with _patches(pid_alive=True, process_start_time=111):
            self.reg.set_kk_owner(4567, "善木木")
        with _patches(pid_alive=False):
            self.assertEqual(self.reg.player_of_kk_pid(4567), "")
            self.assertEqual(self.reg.kk_pid_of("善木木"), 0)

    def test_pid_reuse_detected_by_start_time(self):
        """PID 被新进程复用（启动时间不一致）时映射失效。"""
        with _patches(pid_alive=True, process_start_time=111):
            self.reg.set_kk_owner(4567, "善木木")
        # 同 PID 但启动时间不同 → PID 复用
        with _patches(pid_alive=True, process_start_time=222):
            self.assertEqual(self.reg.player_of_kk_pid(4567), "")
            self.assertEqual(self.reg.kk_pid_of("善木木"), 0)


class TestWindowRecords(unittest.TestCase):
    """1.4 已认领窗口记录。"""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.reg = _reg_in(self._td.name)

    def tearDown(self):
        self._td.cleanup()

    def test_record_and_read(self):
        """kk_room 记录按窗口 PID 写入并可读回。"""
        with _patches(window_pid=4567, parent_pid=4567, is_window=True):
            kk_pid = self.reg.record_window("kk_room", 100)
            self.assertEqual(kk_pid, 4567)
            self.assertEqual(self.reg.window_kk_pid("kk_room", 100), 4567)

    def test_war3_record_uses_parent_pid(self):
        """war3 记录按窗口进程的直接父 PID 写入。"""
        with _patches(window_pid=9000, parent_pid=4567, is_window=True):
            kk_pid = self.reg.record_window("war3", 200)
            self.assertEqual(kk_pid, 4567)
            self.assertEqual(self.reg.window_kk_pid("war3", 200), 4567)

    def test_destroyed_hwnd_entry_removed(self):
        """hwnd 已销毁（IsWindow=False）时记录失效并清条目。"""
        with _patches(window_pid=4567, parent_pid=4567, is_window=True):
            self.reg.record_window("kk_room", 100)
        with _patches(is_window=False):
            self.assertEqual(self.reg.window_kk_pid("kk_room", 100), 0)
        data = json.loads(self.reg.path.read_text(encoding="utf-8"))
        self.assertNotIn("kk_room:100", data["windows"])

    def test_ownership_mismatch_invalidates(self):
        """归属复核不一致（hwnd 复用到其他进程）时记录失效。"""
        with _patches(window_pid=4567, parent_pid=4567, is_window=True):
            self.reg.record_window("kk_room", 100)
        # hwnd 复用：窗口存活但进程已变
        with _patches(is_window=True, window_pid=8888, parent_pid=8888):
            self.assertEqual(self.reg.window_kk_pid("kk_room", 100), 0)

    def test_release_window(self):
        """release_window 清除指定记录。"""
        with _patches(window_pid=4567, parent_pid=4567, is_window=True):
            self.reg.record_window("war3", 300)
            self.reg.release_window("war3", 300)
        data = json.loads(self.reg.path.read_text(encoding="utf-8"))
        self.assertNotIn("war3:300", data["windows"])
