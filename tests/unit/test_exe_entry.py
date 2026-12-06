"""exe 入口改造（§6.3）单元测试：方案选择数据源、float_y 派生注入、互斥键语义。"""

import pytest

from GameBot.config.profiles import activate_profile
from GameBot.config.store import connect, create_account, create_profile
from GameBot.config.system.core import Config
from GameBot.runner.ui.config_select import DEFAULT_OPTION_LABEL, list_profile_options


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path / "test.db")
    yield c
    c.close()


class TestListProfileOptions:
    def test_empty_db_only_default(self, conn):
        options, error = list_profile_options("endless.endless", conn=conn)
        assert error == ""
        assert len(options) == 1
        assert options[0][0] == DEFAULT_OPTION_LABEL
        assert options[0][1] is None

    def test_profiles_filtered_by_task_and_enabled(self, conn):
        create_account(conn, "善木木")
        create_profile(conn, name="endless_善木木", task="endless.endless", account="善木木")
        create_profile(conn, name="fishing_善木木", task="others.fishing", account="善木木")
        options, _ = list_profile_options("endless.endless", conn=conn)
        # 默认配置 + 1 个 endless 方案（fishing 被过滤）
        assert len(options) == 2
        label, profile = options[1]
        assert profile["name"] == "endless_善木木"
        assert "善木木" in label  # 标签带账号后缀

    def test_disabled_profile_excluded(self, conn):
        create_account(conn, "善木木")
        pid = create_profile(conn, name="p1", task="endless.endless", account="善木木")
        conn.execute("UPDATE profiles SET enabled = 0 WHERE id = ?", (pid,))
        conn.commit()
        options, _ = list_profile_options("endless.endless", conn=conn)
        assert len(options) == 1  # 仅剩默认配置

    def test_db_error_returns_default_with_message(self):
        # 不可用的连接（已关闭）→ 报错但不崩溃，回退项仍在
        import pathlib
        import tempfile

        c = connect(pathlib.Path(tempfile.mkdtemp()) / "t.db")
        c.close()
        options, error = list_profile_options("endless.endless", conn=c)
        assert error != ""
        assert len(options) == 1
        assert options[0][1] is None


class TestExeEnvOverrides:
    """frozen 环境覆盖只按完整 KK 闭包加载 KK 缓存。"""

    def test_ingame_task_does_not_load_kk_cache(self, monkeypatch):
        from GameBot.runner import exe_entry

        calls = []

        def fake_load_task(name):
            calls.append(name)
            return {}

        monkeypatch.setattr(exe_entry.config, "load_task", fake_load_task)
        exe_entry.apply_exe_env_overrides({"kk": {"hotkeys": {"inventory_slots": []}}})
        assert "base" in calls
        assert "war3.jiubing2" in calls
        assert "kk" not in calls

    def test_full_kk_task_loads_kk_cache(self, monkeypatch):
        from GameBot.runner import exe_entry

        calls = []

        def fake_load_task(name):
            calls.append(name)
            return {}

        monkeypatch.setattr(exe_entry.config, "load_task", fake_load_task)
        exe_entry.apply_exe_env_overrides({"kk": {"window_title": "KK官方对战平台"}})
        assert "kk" in calls


class TestFloatXYInjection:
    """accounts.float_x/float_y → base.float_window.x/y 派生注入（多开浮窗错位）。"""

    def test_float_xy_injected_from_account(self, conn):
        create_account(conn, "岁月神偷", float_x=300, float_y=500)
        create_profile(conn, name="p1", task="endless.endless_single", account="岁月神偷")
        cfg = Config()
        profile = {"id": 1, "name": "p1", "task": "endless.endless_single", "account": "岁月神偷", "hero": ""}
        activate_profile(cfg, conn, profile)
        result = cfg.load_task("war3.jiubing2.tasks.endless.endless_single")
        assert result.get("base", {}).get("float_window", {}).get("x") == 300
        assert result.get("base", {}).get("float_window", {}).get("y") == 500
        cfg.clear_user_context()

    def test_no_account_no_injection(self):
        cfg = Config()
        result = cfg.load_task("war3.jiubing2.tasks.endless.endless_single")
        # 无上下文：float_window.y 保持出厂值（不为 500）
        assert result.get("base", {}).get("float_window", {}).get("y") != 500

    def test_target_player_derived_from_account(self, conn):
        create_account(conn, "善木木")
        create_profile(conn, name="p1", task="endless.endless_single", account="善木木")
        cfg = Config()
        profile = {"id": 1, "name": "p1", "task": "endless.endless_single", "account": "善木木", "hero": ""}
        activate_profile(cfg, conn, profile)
        result = cfg.load_task("war3.jiubing2.tasks.endless.endless_single")
        node = result
        for seg in "war3.jiubing2.tasks.endless.endless_single".split("."):
            node = node.get(seg, {})
        assert node.get("target_player") == "善木木"
        cfg.clear_user_context()
