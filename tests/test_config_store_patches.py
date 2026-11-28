"""用户层存储 + 补丁引擎 + 方案加载的单元测试。

覆盖混合架构核心行为：SQLite schema、四级作用域合并、类型校验失效、
provenance 追踪、英雄切换、target_player 派生注入。
"""

import pytest

from GameBot.config.patches import apply_patches
from GameBot.config.profiles import load_task_with_profile
from GameBot.config.store import (
    connect,
    create_account,
    create_profile,
    copy_profile,
    list_profiles,
    upsert_override,
)
from GameBot.config.store.repo import list_orphaned_overrides
from GameBot.config.system.core import Config, config

TASK = "war3.jiubing2.tasks.endless.endless"
P_TQ = "war3.jiubing2.command.task_query"
P_GAMES = "war3.jiubing2.tasks.endless.endless.games"
P_ABSORB = "hero.shard.is_absorb"


@pytest.fixture()
def conn(tmp_path):
    c = connect(tmp_path / "test.db")
    yield c
    c.close()


@pytest.fixture()
def profile_ctx(conn):
    create_account(conn, "测试号", float_y=100)
    pid = create_profile(conn, "测试方案", "endless.endless", "测试号")
    return pid, {"id": pid, "name": "测试方案", "task": "endless.endless", "account": "测试号", "hero": ""}


class TestStore:
    def test_schema_auto_created(self, conn):
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"accounts", "profiles", "overrides"} <= tables

    def test_copy_profile_includes_overrides(self, conn, profile_ctx):
        pid, _ = profile_ctx
        upsert_override(conn, f"profile:{pid}", P_GAMES, 20)
        new_id = copy_profile(conn, pid, "副本")
        rows = conn.execute("SELECT value FROM overrides WHERE scope = ?", (f"profile:{new_id}",)).fetchall()
        assert len(rows) == 1
        assert "20" in rows[0][0]

    def test_upsert_resurrects_orphaned(self, conn):
        upsert_override(conn, "global", "a.b", 1)
        conn.execute("UPDATE overrides SET status='orphaned' WHERE scope='global' AND path='a.b'")
        conn.commit()
        upsert_override(conn, "global", "a.b", 2)
        row = conn.execute("SELECT status FROM overrides WHERE scope='global' AND path='a.b'").fetchone()
        assert row[0] == "active"


class TestPatchEngine:
    def test_scope_priority(self):
        result = {"a": {"b": 1}}
        patches = [
            {"id": 1, "scope": "profile:1", "path": "a.b", "value": 20, "status": "active"},
            {"id": 2, "scope": "global", "path": "a.b", "value": 50, "status": "active"},
            {"id": 3, "scope": "task:endless.endless", "path": "a.b", "value": 30, "status": "active"},
        ]
        apply_patches(result, patches)
        assert result["a"]["b"] == 20  # profile 最具体，赢

    def test_type_mismatch_skipped(self, conn):
        result = {"a": {"b": 1}}
        upsert_override(conn, "global", "a.b", "abc")
        from GameBot.config.store.repo import list_overrides_for
        patches = list_overrides_for(conn)
        applied, invalid = apply_patches(result, patches, conn=conn)
        assert result["a"]["b"] == 1  # 未生效
        assert len(applied) == 0 and len(invalid) == 1
        assert len(list_orphaned_overrides(conn)) == 1  # 已标记回库

    def test_subtree_replaced_wholesale(self):
        result = {"points": [{"coords": [1, 2], "extra": 9}]}
        patches = [{"id": 1, "scope": "global", "path": "points", "value": [{"coords": [3, 4]}], "status": "active"}]
        apply_patches(result, patches)
        assert result["points"] == [{"coords": [3, 4]}]  # 整树替换，不逐元素合并

    def test_bool_not_accepted_as_int(self):
        result = {"a": 5}
        patches = [{"id": 1, "scope": "global", "path": "a", "value": True, "status": "active"}]
        applied, invalid = apply_patches(result, patches)
        assert result["a"] == 5 and len(invalid) == 1


class TestProfileLoad:
    def test_pure_chain(self):
        Config.reset()
        result, prov = load_task_with_profile(TASK, None, conn=None, cfg=config)
        assert result["war3"]["jiubing2"]["command"]["task_query"] == "-rw"
        assert result["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["games"] == 8

    def test_patch_applied_with_provenance(self, conn, profile_ctx):
        Config.reset()
        _pid, profile = profile_ctx
        upsert_override(conn, "global", P_TQ, "-task")
        upsert_override(conn, f"profile:{profile['id']}", P_GAMES, 20)
        result, prov = load_task_with_profile(TASK, profile, conn=conn, cfg=config)
        assert result["war3"]["jiubing2"]["command"]["task_query"] == "-task"
        assert prov[P_TQ][-1] == "<补丁:global>"
        assert prov[P_TQ][0] == "war3.jiubing2"  # TOML 来源在前
        assert result["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["games"] == 20

    def test_target_player_injected(self, conn, profile_ctx):
        Config.reset()
        _pid, profile = profile_ctx
        result, _ = load_task_with_profile(TASK, profile, conn=conn, cfg=config)
        assert result["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["target_player"] == "测试号"

    def test_hero_switch(self, conn, profile_ctx):
        Config.reset()
        pid, profile = profile_ctx
        profile["hero"] = "paladin"
        result, _ = load_task_with_profile(TASK, profile, conn=conn, cfg=config)
        assert result["hero"].get("name") == "圣骑士"

    def test_leaf_provenance_exists(self):
        """深层叶子路径也有 provenance（builder._prov_mark_tree 增强）。"""
        Config.reset()
        result, prov = load_task_with_profile(TASK, None, conn=None, cfg=config)
        assert prov.get(P_TQ) == ["war3.jiubing2"]
        assert prov.get(P_ABSORB)[0].startswith("war3.jiubing2.heroes.")
