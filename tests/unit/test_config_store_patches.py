"""用户层存储 + 补丁引擎 + 方案加载的单元测试。

覆盖混合架构核心行为：SQLite schema、四级作用域合并、类型校验失效、
provenance 追踪、英雄切换、target_player 派生注入。
"""

import pytest

from GameBot.config.patches import apply_patches
from GameBot.config.profiles import load_task_with_profile
from GameBot.config.store import (
    RouteNameConflictError,
    connect,
    copy_profile,
    create_account,
    create_profile,
    create_route,
    delete_route,
    get_route,
    init_schema,
    list_profiles,
    list_routes,
    update_route,
    upsert_override,
)
from GameBot.config.store.repo import list_orphaned_overrides
from GameBot.config.system.core import Config, config

TASK = "war3.jiubing2.tasks.endless.endless"
P_TQ = "war3.jiubing2.command.task_query"
P_GAMES = "war3.jiubing2.tasks.endless.endless.loop.count"
P_ABSORB = "hero.shard.is_absorb"


@pytest.fixture()
def conn(tmp_path):
    c = connect(tmp_path / "test.db", migrate_paths=False)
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
        result, prov, _events = load_task_with_profile(TASK, None, conn=None, cfg=config)
        assert result["war3"]["jiubing2"]["command"]["task_query"] == "-rw"
        assert result["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["loop"]["count"] == 8

    def test_patch_applied_with_provenance(self, conn, profile_ctx):
        Config.reset()
        _pid, profile = profile_ctx
        upsert_override(conn, "global", P_TQ, "-task")
        upsert_override(conn, f"profile:{profile['id']}", P_GAMES, 20)
        result, prov, _events = load_task_with_profile(TASK, profile, conn=conn, cfg=config)
        assert result["war3"]["jiubing2"]["command"]["task_query"] == "-task"
        assert prov[P_TQ][-1] == "<补丁:global>"
        assert prov[P_TQ][0] == "war3.jiubing2"  # YAML 来源在前
        assert result["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["loop"]["count"] == 20

    def test_target_player_injected(self, conn, profile_ctx):
        Config.reset()
        _pid, profile = profile_ctx
        result, _prov, _ev = load_task_with_profile(TASK, profile, conn=conn, cfg=config)
        assert result["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["target_player"] == "测试号"

    def test_hero_switch(self, conn, profile_ctx):
        Config.reset()
        pid, profile = profile_ctx
        profile["hero"] = "paladin"
        result, _prov, _ev = load_task_with_profile(TASK, profile, conn=conn, cfg=config)
        assert result["hero"].get("name") == "圣骑士"

    def test_hero_injected_for_task_without_native_hero(self, conn):
        """刷装备/声望类任务无默认英雄也可按方案注入英雄；任务物品栏覆盖英雄默认栏。"""
        Config.reset()
        profile = {"id": 1, "name": "刷装备测试", "task": "others.patrol_loot", "account": "", "hero": "paladin"}
        result, _prov, _ev = load_task_with_profile(
            "war3.jiubing2.tasks.others.patrol_loot", profile, conn=conn, cfg=config
        )
        hero = result["hero"]
        assert hero.get("name") == "圣骑士"
        assert hero.get("skills")  # 路线动作可按英雄池解析技能
        assert {x["slot"]: x["item_id"] for x in hero.get("inventory", [])} == {4: 6, 5: 9, 6: 0}

    def test_leaf_provenance_exists(self):
        """深层叶子路径也有 provenance（builder._prov_mark_tree 增强）。"""
        Config.reset()
        result, prov, _events = load_task_with_profile(TASK, None, conn=None, cfg=config)
        assert prov.get(P_TQ) == ["war3.jiubing2"]
        assert prov.get(P_ABSORB)[0].startswith("war3.jiubing2.heroes.")


# ==================== 1.2 迁移框架 / 1.3 CRUD / 1.4 导出导入 ====================

import json
import sqlite3

import pytest as _pytest

from GameBot.config.store import (
    MigrationError,
    export_data,
    export_to_file,
    get_account,
    import_data,
    update_account,
    update_profile,
)
from GameBot.config.store.db import migrate_if_needed
from GameBot.config.store.repo import (
    delete_account,
    get_profile,
    list_overrides_for,
    list_world_facts,
    upsert_world_fact,
)


class TestMigrationFramework:
    def test_differential_migration_preserves_data(self, tmp_path):
        """注入差量迁移：数据保留且版本号更新。"""
        db_file = tmp_path / "mig.db"
        c = connect(db_file)
        create_account(c, "迁移号")
        c.close()

        # 重开并注入模拟下一版迁移（加列）
        c = sqlite3.connect(str(db_file))
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")

        def v7_add_column(conn):
            conn.execute("ALTER TABLE accounts ADD COLUMN test_col TEXT DEFAULT 'v7'")

        ran = migrate_if_needed(c, db_file, migrations={7: v7_add_column}, target_version=7)
        assert ran is True
        assert c.execute("PRAGMA user_version").fetchone()[0] == 7
        row = c.execute("SELECT nickname, test_col FROM accounts WHERE nickname='迁移号'").fetchone()
        assert row is not None and row["test_col"] == "v7"  # 数据保留
        c.close()
        # 备份文件已生成（迁移前版本为 v5）
        assert list(tmp_path.glob("mig.db.bak-v6-*"))

    def test_migration_failure_restores_backup(self, tmp_path):
        """迁移失败：原库恢复、抛 MigrationError 且消息含备份位置。"""
        db_file = tmp_path / "fail.db"
        c = connect(db_file)
        create_account(c, "保护号")
        c.close()

        c = sqlite3.connect(str(db_file))
        c.row_factory = sqlite3.Row

        def bad_migration(conn):
            conn.execute("THIS IS NOT SQL")

        with _pytest.raises(MigrationError) as exc:
            migrate_if_needed(c, db_file, migrations={7: bad_migration}, target_version=7)
        assert ".bak-v6-" in str(exc.value)  # 消息含备份位置
        # 原库恢复：数据在、版本号仍是 6
        c2 = sqlite3.connect(str(db_file))
        assert c2.execute("PRAGMA user_version").fetchone()[0] == 6
        assert c2.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 1
        c2.close()

    def test_no_migration_when_current(self, tmp_path):
        db_file = tmp_path / "cur.db"
        c = connect(db_file)
        assert migrate_if_needed(c, db_file) is False  # 版本已最新，无迁移
        c.close()

    def test_legacy_root_db_relocated_to_db_dir(self, tmp_path, monkeypatch):
        """旧版根目录 user_config.db 自动迁入 db 子目录，账号数据与迁移备份保留。"""
        from GameBot.config.store.db import db_path, legacy_db_path

        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        legacy = legacy_db_path()
        legacy.parent.mkdir(parents=True, exist_ok=True)
        old = connect(legacy, migrate_paths=False)
        create_account(old, "迁移号", float_y=123)
        old.close()

        backup = legacy.with_name(f"{legacy.name}.bak-v4-test")
        backup.write_text("backup", encoding="utf-8")
        wal = legacy.with_name(legacy.name + "-wal")
        shm = legacy.with_name(legacy.name + "-shm")
        wal.write_text("wal", encoding="utf-8")
        shm.write_text("shm", encoding="utf-8")

        migrated = connect(migrate_paths=False)
        try:
            row = migrated.execute("SELECT nickname, float_y FROM accounts WHERE nickname='迁移号'").fetchone()
            assert dict(row) == {"nickname": "迁移号", "float_y": 123}
        finally:
            migrated.close()

        target = db_path()
        assert target == tmp_path / "GameBot" / "db" / "user_config.db"
        assert target.exists()
        assert not legacy.exists()
        assert not wal.exists()
        assert not shm.exists()
        assert not backup.exists()
        assert (target.parent / backup.name).read_text(encoding="utf-8") == "backup"

    def test_legacy_db_relocation_failure_preserves_original(self, tmp_path, monkeypatch):
        """旧库损坏导致搬迁失败：原库保留原位，不留下半成品新库。"""
        from GameBot.config.store.db import db_path, legacy_db_path

        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        legacy = legacy_db_path()
        legacy.parent.mkdir(parents=True, exist_ok=True)
        legacy.write_bytes(b"not a sqlite database")

        with _pytest.raises(MigrationError, match="迁移到 db 目录失败"):
            connect(migrate_paths=False)

        assert legacy.exists()
        assert not db_path().exists()
        assert not (db_path().parent / ".user_config.db.relocating").exists()


class TestCrudCompletion:
    def test_account_crud_roundtrip(self, conn):
        create_account(conn, "号甲", float_x=300, float_y=120, note="主号")
        assert get_account(conn, "号甲") == {"nickname": "号甲", "float_x": 300, "float_y": 120, "note": "主号"}
        update_account(conn, "号甲", float_x=320, float_y=200)
        assert get_account(conn, "号甲")["float_x"] == 320
        assert get_account(conn, "号甲")["float_y"] == 200
        assert get_account(conn, "号甲")["note"] == "主号"  # None 字段不动
        delete_account(conn, "号甲")
        assert get_account(conn, "号甲") is None

    def test_profile_update_fields(self, conn):
        create_account(conn, "号乙")
        pid = create_profile(conn, "方案甲", "endless.endless", "号乙")
        update_profile(conn, pid, name="方案乙", hero="paladin", enabled=False)
        p = get_profile(conn, pid)
        assert p["name"] == "方案乙" and p["hero"] == "paladin" and p["enabled"] == 0

    def test_unique_scope_path_constraint(self, conn):
        upsert_override(conn, "global", "x.y", 1)
        upsert_override(conn, "global", "x.y", 2)  # UPSERT 不报错
        rows = conn.execute("SELECT COUNT(*) FROM overrides WHERE scope='global' AND path='x.y'").fetchone()
        assert rows[0] == 1  # 仍一行
        # 直接 INSERT 违反 UNIQUE 必须报错
        with _pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO overrides(scope, path, value) VALUES ('global', 'x.y', '3')")

    def test_account_delete_cascades_profiles(self, conn):
        create_account(conn, "级联号")
        pid = create_profile(conn, "级联方案", "endless.endless", "级联号")
        upsert_override(conn, f"profile:{pid}", "a.b", 1)
        upsert_override(conn, "account:级联号", "c.d", 2)
        delete_account(conn, "级联号")
        assert get_profile(conn, pid) is None  # 外键级联
        assert list_overrides_for(conn, account="级联号", profile_id=pid) == []


class TestExportImport:
    def _seed(self, conn):
        create_account(conn, "备份号", float_y=150, note="注")
        pid = create_profile(conn, "备份方案", "endless.endless", "备份号", hero="paladin")
        upsert_override(conn, "global", "g.k", 1)
        upsert_override(conn, f"profile:{pid}", "p.k", [1, 2])
        return pid

    def test_export_wipe_import_consistent(self, tmp_path):
        src = connect(tmp_path / "src.db")
        self._seed(src)
        data = export_data(src)
        assert data["version"] == 3 and len(data["accounts"]) == 1

        # 全新库导入
        dst = connect(tmp_path / "dst.db")
        report = import_data(dst, data)
        assert report["accounts"]["imported"] == 1
        assert report["profiles"]["imported"] == 1
        assert report["overrides"]["imported"] == 2
        # 内容一致（方案 id 重映射后语义等价）
        assert get_account(dst, "备份号")["float_y"] == 150
        profiles = list_profiles(dst)
        assert len(profiles) == 1 and profiles[0]["hero"] == "paladin"
        ovs = list_overrides_for(dst, profile_id=profiles[0]["id"])
        paths = {o["path"] for o in ovs}
        assert "p.k" in paths  # profile 作用域补丁已重映射到新 id
        src.close()
        dst.close()

    def test_import_conflict_callback(self, tmp_path):
        src = connect(tmp_path / "s.db")
        self._seed(src)
        data = export_data(src)
        src.close()

        dst = connect(tmp_path / "d.db")
        create_account(dst, "备份号", float_y=100)  # 与导入冲突
        calls = []

        def decide(kind, key, existing, incoming):
            calls.append((kind, key))
            return "import"

        report = import_data(dst, data, on_conflict=decide)
        assert ("account", "备份号") in calls  # 冲突回调被触发
        assert get_account(dst, "备份号")["float_y"] == 150  # import 抉择生效
        assert report["accounts"]["conflicts"][0]["choice"] == "import"
        dst.close()

    def test_import_default_keeps_existing(self, tmp_path):
        src = connect(tmp_path / "s2.db")
        self._seed(src)
        data = export_data(src)
        src.close()

        dst = connect(tmp_path / "d2.db")
        create_account(dst, "备份号", float_y=100)
        upsert_override(dst, "global", "g.k", 99)  # 与导入冲突
        import_data(dst, data)  # 无回调 → 默认 keep
        assert get_account(dst, "备份号")["float_y"] == 100  # 未被静默覆盖
        gk = [o for o in list_overrides_for(dst) if o["path"] == "g.k"]
        assert gk[0]["value"] == 99
        dst.close()

    def test_export_import_file_roundtrip(self, tmp_path):
        src = connect(tmp_path / "fs.db")
        self._seed(src)
        out = export_to_file(src, tmp_path / "backup.json")
        assert out.exists()
        loaded = json.loads(out.read_text(encoding="utf-8"))
        assert loaded["accounts"][0]["nickname"] == "备份号"
        src.close()

    def test_export_import_routes_roundtrip(self, tmp_path):
        """用户路线随备份导出/导入，嵌套 JSON 内容原样恢复。"""
        src = connect(tmp_path / "route-src.db")
        content = {"points": [{"desc": "备份点", "mini_coords": [1, 2], "coords": [3, 4]}]}
        create_route(src, "backup_route", "备份路线", "execution", content)
        data = export_data(src)
        assert data["version"] == 3
        assert data["routes"][0]["id"] == "backup_route"
        assert data["routes"][0]["content"] == content
        src.close()

        dst = connect(tmp_path / "route-dst.db")
        report = import_data(dst, data)
        assert report["routes"]["imported"] == 1
        row = get_route(dst, "backup_route")
        assert row["name"] == "备份路线"
        assert row["type"] == "execution"
        assert row["content"] == content
        dst.close()

    def test_import_route_conflict_callback_import_replaces(self, tmp_path):
        """路线冲突回调选择 import 时，导入行完整替换现有行。"""
        src = connect(tmp_path / "route-conflict-src.db")
        create_route(src, "same_route", "导入路线", "execution", {"points": [{"desc": "新"}]})
        data = export_data(src)
        src.close()

        dst = connect(tmp_path / "route-conflict-dst.db")
        create_route(dst, "same_route", "现有路线", "execution", {"points": [{"desc": "旧"}]})
        calls = []

        def decide(kind, key, existing, incoming):
            calls.append((kind, key, existing["name"], incoming["name"]))
            return "import"

        report = import_data(dst, data, on_conflict=decide)
        assert ("route", "same_route", "现有路线", "导入路线") in calls
        assert report["routes"]["conflicts"][0]["choice"] == "import"
        row = get_route(dst, "same_route")
        assert row["name"] == "导入路线"
        assert row["content"] == {"points": [{"desc": "新"}]}
        dst.close()

    def test_import_route_default_keeps_existing(self, tmp_path):
        """无冲突回调时默认 keep，不静默覆盖现有用户路线。"""
        src = connect(tmp_path / "route-keep-src.db")
        create_route(src, "same_route", "导入路线", "execution", {"points": [{"desc": "新"}]})
        data = export_data(src)
        src.close()

        dst = connect(tmp_path / "route-keep-dst.db")
        create_route(dst, "same_route", "现有路线", "execution", {"points": [{"desc": "旧"}]})
        report = import_data(dst, data)
        assert report["routes"]["kept"] == 1
        row = get_route(dst, "same_route")
        assert row["name"] == "现有路线"
        assert row["content"] == {"points": [{"desc": "旧"}]}
        dst.close()

    def test_import_route_name_conflict_different_id(self, tmp_path):
        """显示名冲突但 id 不同：import 抉择后移除冲突行并保留导入 id。"""
        src = connect(tmp_path / "route-name-src.db")
        create_route(src, "new_route", "同名路线", "execution", {"points": []})
        data = export_data(src)
        src.close()

        dst = connect(tmp_path / "route-name-dst.db")
        create_route(dst, "old_route", "同名路线", "execution", {"points": [{"desc": "旧"}]})
        import_data(dst, data, on_conflict=lambda *_: "import")
        assert get_route(dst, "old_route") is None
        assert get_route(dst, "new_route")["name"] == "同名路线"
        dst.close()

    def test_import_v1_backup_without_routes(self, conn):
        """v1 旧备份没有 routes 字段也能导入。"""
        report = import_data(conn, {"version": 1, "accounts": [], "profiles": [], "overrides": []})
        assert report["routes"]["imported"] == 0
        assert report["warnings"] == []


# ==================== 2.2 校验器 / 2.3 来源链 ====================

from GameBot.config.patches import build_layer_chain
from GameBot.config.store.repo import mark_orphaned


class TestPatchValidation:
    def test_path_not_exists_orphaned(self, conn):
        """路径不存在于配置树 → 失效标记 orphaned，加载不中断。"""
        result = {"a": {"b": 1}}
        upsert_override(conn, "global", "a.c", 5)  # 路径不存在
        upsert_override(conn, "global", "a.b", 9)  # 有效补丁对照
        from GameBot.config.store.repo import list_overrides_for

        patches = list_overrides_for(conn)
        applied, invalid = apply_patches(result, patches, conn=conn)
        assert result["a"]["b"] == 9  # 有效补丁正常生效，加载不中断
        assert "c" not in result["a"]  # 失效补丁未写入
        assert len(applied) == 1 and len(invalid) == 1
        orphans = list_orphaned_overrides(conn)
        assert len(orphans) == 1 and orphans[0]["path"] == "a.c"

    def test_orphaned_resurrected_when_valid_again(self, conn):
        """orphaned 补丁重新有效时自动复活（记录永不删除）。"""
        result = {"a": {"b": 1}}
        upsert_override(conn, "global", "a.b", 7)
        from GameBot.config.store.repo import list_overrides_for

        patch = list_overrides_for(conn)[0]
        mark_orphaned(conn, patch["id"], True)
        patches = list_overrides_for(conn)
        applied, invalid = apply_patches(result, patches, conn=conn)
        assert result["a"]["b"] == 7  # 复活后正常生效
        assert len(applied) == 1 and len(invalid) == 0
        assert list_orphaned_overrides(conn) == []  # 已复活回 active

    def test_orphaned_stays_when_still_invalid(self, conn):
        """仍然失效的 orphaned 补丁保持失效状态。"""
        result = {"a": {"b": 1}}
        upsert_override(conn, "global", "gone.path", 7)
        from GameBot.config.store.repo import list_overrides_for

        patch = list_overrides_for(conn)[0]
        mark_orphaned(conn, patch["id"], True)
        patches = list_overrides_for(conn)
        applied, invalid = apply_patches(result, patches, conn=conn)
        assert len(applied) == 0 and len(invalid) == 1
        assert len(list_orphaned_overrides(conn)) == 1


class TestLayerChain:
    def test_chain_with_patch_layers(self):
        """build_layer_chain：YAML 层与补丁层按写入顺序完整（含各层原始值）。"""
        events = [
            ("a.b", "war3.jiubing2", 99),
            ("a.b", "war3.jiubing2.tasks.endless.endless", 50),
            ("a.b", "<补丁:global>", 30),
            ("a.b", "<补丁:profile:1>", 20),
            ("x.y", "war3.jiubing2", 1),  # 干扰项
        ]
        chain = build_layer_chain(events, "a.b")
        assert [c["source"] for c in chain] == [
            "war3.jiubing2",
            "war3.jiubing2.tasks.endless.endless",
            "<补丁:global>",
            "<补丁:profile:1>",
        ]
        assert [c["value"] for c in chain] == [99, 50, 30, 20]

    def test_builder_events_record_toml_layers(self):
        """builder 写入事件：继承链多层写同一路径均有记录。"""
        Config.reset()
        events: list = []
        order: list = []
        config._resolve_order(TASK, order, [], set())
        config._build(order, {}, events)
        # task_query 在 jiubing2.yaml 定义，应至少有一层 YAML 写入事件
        layers = build_layer_chain(events, P_TQ)
        assert len(layers) >= 1
        assert layers[0]["source"].startswith("war3.jiubing2")
        assert layers[-1]["value"] == "-rw"

    def test_patch_events_append_after_toml(self, conn, profile_ctx):
        """补丁层事件追加在 YAML 层之后，来源链完整可查。"""
        Config.reset()
        _pid, profile = profile_ctx
        upsert_override(conn, "global", P_TQ, "-task")
        events: list = []
        order: list = []
        config._resolve_order(TASK, order, [], set())
        result = config._build(order, {}, events)
        patches = list_overrides_for(conn)
        apply_patches(result, patches, events=events)
        chain = build_layer_chain(events, P_TQ)
        assert chain[-1] == {"source": "<补丁:global>", "value": "-task"}
        assert chain[0]["value"] == "-rw"  # YAML 层原始值可查


# ==================== 2.5 路径迁移表 ====================

from GameBot.config.store.path_migrations import apply_path_migrations


class TestPathMigrations:
    def _write_migrations(self, tmp_path, entries):
        f = tmp_path / "path_migrations.json"
        f.write_text(json.dumps({"migrations": entries}, ensure_ascii=False), encoding="utf-8")
        return f

    def test_old_path_rewritten(self, conn, tmp_path):
        """旧路径补丁被改写为新路径，值不变。"""
        upsert_override(conn, "global", "a.old", 42)
        upsert_override(conn, "global", "a.old.sub", "x")  # 子路径前缀改写
        mig = self._write_migrations(tmp_path, [{"version": "0.2.0", "paths": {"a.old": "a.new"}}])
        report = apply_path_migrations(conn, "0.2.0", mig)
        assert report["rewritten"] == 2
        paths = {o["path"]: o["value"] for o in list_overrides_for(conn)}
        assert paths.get("a.new") == 42
        assert paths.get("a.new.sub") == "x"
        assert "a.old" not in paths

    def test_null_marks_orphaned(self, conn, tmp_path):
        """null 删除标记：补丁标记 orphaned 而非删除。"""
        upsert_override(conn, "global", "gone.field", 1)
        mig = self._write_migrations(tmp_path, [{"version": "0.2.0", "paths": {"gone.field": None}}])
        report = apply_path_migrations(conn, "0.2.0", mig)
        assert report["orphaned"] == 1
        orphans = list_orphaned_overrides(conn)
        assert len(orphans) == 1 and orphans[0]["path"] == "gone.field"  # 记录保留

    def test_no_migration_entry_stays(self, conn, tmp_path):
        """无迁移条目的路径不动；已应用过的版本不重复应用。"""
        upsert_override(conn, "global", "untouched.path", 3)
        mig = self._write_migrations(tmp_path, [{"version": "0.2.0", "paths": {"other.path": "other.new"}}])
        report = apply_path_migrations(conn, "0.2.0", mig)
        assert report["rewritten"] == 0
        assert list_overrides_for(conn)[0]["path"] == "untouched.path"
        # 再次启动：版本已记录，不重复应用
        report2 = apply_path_migrations(conn, "0.2.0", mig)
        assert report2["applied_versions"] == []

    def test_differential_by_version(self, conn, tmp_path):
        """按 DB 记录版本差量应用：只跑 (stored, app] 区间条目。"""
        upsert_override(conn, "global", "v1.path", 1)
        mig = self._write_migrations(
            tmp_path,
            [
                {"version": "0.1.0", "paths": {"ancient.path": "ancient.new"}},
                {"version": "0.2.0", "paths": {"v1.path": "v2.path"}},
            ],
        )
        # 模拟库里已记录 0.1.0（0.1.0 的条目不应再应用）
        from GameBot.config.store.path_migrations import set_meta

        set_meta(conn, "app_version", "0.1.0")
        upsert_override(conn, "global", "ancient.path", 9)  # 若被重复应用会改写它
        report = apply_path_migrations(conn, "0.2.0", mig)
        assert report["applied_versions"] == ["0.2.0"]  # 只有 (0.1.0, 0.2.0] 区间条目
        paths = {o["path"] for o in list_overrides_for(conn)}
        assert "v2.path" in paths  # 0.2.0 条目已应用
        assert "ancient.path" in paths  # 0.1.0 条目未重复应用

    def test_conflict_marks_orphaned(self, conn, tmp_path):
        """改写目标已有同 scope 补丁：被改写补丁标记失效而非覆盖。"""
        upsert_override(conn, "global", "a.old", 1)
        upsert_override(conn, "global", "a.new", 2)  # 冲突占位
        mig = self._write_migrations(tmp_path, [{"version": "0.2.0", "paths": {"a.old": "a.new"}}])
        report = apply_path_migrations(conn, "0.2.0", mig)
        assert report["conflicts"]  # 冲突被记录
        assert report["orphaned"] == 1
        paths = {o["path"]: o["value"] for o in list_overrides_for(conn)}
        assert paths["a.new"] == 2  # 既有值未被覆盖


# ==================== 3.2 --profile 入口集成 ====================

from GameBot.config.profiles import entry_profile_setup, find_profile, split_entry_args


class TestProfileEntry:
    def test_split_entry_args(self):
        assert split_entry_args(["--profile", "方案甲"]) == ("方案甲", [])
        assert split_entry_args(["--profile=9"]) == ("9", [])
        assert split_entry_args([]) == (None, [])
        assert split_entry_args(["--help"]) == (None, ["--help"])

    def test_find_profile_by_name_and_id(self, conn, profile_ctx):
        pid, profile = profile_ctx
        assert find_profile(conn, str(pid))["id"] == pid
        assert find_profile(conn, "测试方案")["id"] == pid
        assert find_profile(conn, "不存在") is None

    def test_target_player_flows_to_task_view(self, conn, profile_ctx):
        """单元级集成：方案上下文安装后 target_player 进入任务视图（claim 流程数据源）。"""
        Config.reset()
        pid, profile = profile_ctx
        # 模拟入口：--profile 测试方案
        prof, _rest = entry_profile_setup(config, ["--profile", "测试方案"], "endless.endless", conn=conn)
        assert prof is not None
        cfg = config.load_task(TASK)
        from GameBot.config import get_task_view

        view = get_task_view(cfg, TASK)
        assert view.get("target_player") == "测试号"  # 方案账号进入 claim 链路数据源
        config.clear_user_context()

    def test_missing_profile_exits(self, conn):
        """方案不存在 → SystemExit（启动前提校验）。"""
        Config.reset()
        with _pytest.raises(SystemExit):
            entry_profile_setup(config, ["--profile", "绝对不存在的方案名xyz"], "endless.endless", conn=conn)


class TestProfileBusiness:
    def test_copy_profiles_independent(self, conn, profile_ctx):
        """复制方案后两方案独立：改其一不影响另一个。"""
        pid, _ = profile_ctx
        upsert_override(conn, f"profile:{pid}", P_GAMES, 20)
        new_id = copy_profile(conn, pid, "副本")
        # 改副本不影响原方案
        upsert_override(conn, f"profile:{new_id}", P_GAMES, 99)
        orig = [o for o in list_overrides_for(conn, profile_id=pid) if o["scope"] == f"profile:{pid}"]
        assert orig[0]["value"] == 20
        # 原方案新增补丁不影响副本
        upsert_override(conn, f"profile:{pid}", "war3.jiubing2.command.task_query", "-x")
        copy_rows = [o for o in list_overrides_for(conn, profile_id=new_id) if o["scope"] == f"profile:{new_id}"]
        assert len(copy_rows) == 1  # 副本仍只有最初那条


# ==================== 3.4/3.5 迁移工具 ====================

from GameBot.config.migrate_legacy import run_migration


class TestMigrateLegacy:
    """迁移工具测试——合成配置树夹具（真实变体已随旧机制废弃删除）。"""

    @staticmethod
    def _make_tree(tmp_path):
        """构造迷你配置树：endless 基任务 + 玩家变体 + shaman 英雄适配链。"""

        def w(rel, content):
            f = tmp_path / "data" / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(content, encoding="utf-8")

        T = "war3/jiubing2/tasks"
        w("war3/jiubing2/heroes/shaman.toml", "extends = []" + chr(10) + "[this]" + chr(10) + 'name = "萨满"' + chr(10))
        w(
            f"{T}/endless/endless.toml",
            "extends = []"
            + chr(10)
            + "[this]"
            + chr(10)
            + 'name = "多局无尽"'
            + chr(10)
            + "games = 8"
            + chr(10)
            + "[task]"
            + chr(10)
            + "wait_time = 180"
            + chr(10),
        )
        w(
            f"{T}/endless/endless_single.toml",
            "extends = []" + chr(10) + "[this]" + chr(10) + 'name = "单局无尽"' + chr(10),
        )
        w(
            f"{T}/endless/endless_善木木.toml",
            'extends = ["war3.jiubing2.tasks.endless.endless"]'
            + chr(10)
            + "[base.float_window]"
            + chr(10)
            + "y = 500"
            + chr(10)
            + "[this]"
            + chr(10)
            + "games = 16"
            + chr(10)
            + 'target_player = "善木木"'
            + chr(10)
            + "[war3]"
            + chr(10)
            + 'bind_mode = "background"'
            + chr(10),
        )
        w(
            f"{T}/endless/endless_single_善木木.toml",
            'extends = ["war3.jiubing2.tasks.endless.endless_single"]'
            + chr(10)
            + "[this]"
            + chr(10)
            + 'target_player = "善木木"'
            + chr(10),
        )
        w(
            f"{T}/others/upgrade_stigmata.toml",
            "extends = []" + chr(10) + "[this]" + chr(10) + 'name = "升级圣痕"' + chr(10),
        )
        w(
            f"{T}/others/upgrade_stigmata_shaman.toml",
            'extends = ["war3.jiubing2.tasks.others.upgrade_stigmata"]'
            + chr(10)
            + "[this]"
            + chr(10)
            + 'combat_mode = "全程平A"'
            + chr(10),
        )
        w(
            f"{T}/others/upgrade_stigmata_shaman_岁月神偷.toml",
            'extends = ["war3.jiubing2.tasks.others.upgrade_stigmata_shaman"]'
            + chr(10)
            + "[this]"
            + chr(10)
            + 'target_player = "岁月神偷"'
            + chr(10),
        )
        return tmp_path / "data"

    def test_migration_accounts_profiles_patches(self, tmp_path):
        """账号/方案/补丁生成且抽查一致。"""
        conn = connect(tmp_path / "mig.db")
        stats, _report = run_migration(conn, self._make_tree(tmp_path), None)
        nicks = {a["nickname"] for a in conn.execute("SELECT nickname FROM accounts").fetchall()}
        assert nicks == {"善木木", "岁月神偷"}
        profiles = {
            p[0]: (p[1], p[2], p[3]) for p in conn.execute("SELECT name, task, account, hero FROM profiles").fetchall()
        }
        assert profiles["endless_善木木"][0] == "endless.endless"
        assert profiles["endless_single_善木木"][0] == "endless.endless_single"  # 最长基匹配
        assert profiles["upgrade_stigmata_shaman_岁月神偷"][0] == "others.upgrade_stigmata"
        assert profiles["upgrade_stigmata_shaman_岁月神偷"][2] == "shaman"  # 英雄入列
        pid = conn.execute("SELECT id FROM profiles WHERE name=?", ("endless_善木木",)).fetchone()[0]
        row = conn.execute(
            "SELECT value FROM overrides WHERE scope=? AND path=?",
            (f"profile:{pid}", "war3.jiubing2.tasks.endless.endless.games"),
        ).fetchone()
        assert row is not None and json.loads(row[0]) == 16
        pid2 = conn.execute("SELECT id FROM profiles WHERE name=?", ("upgrade_stigmata_shaman_岁月神偷",)).fetchone()[0]
        row2 = conn.execute(
            "SELECT value FROM overrides WHERE scope=? AND path=?",
            (f"profile:{pid2}", "war3.jiubing2.tasks.others.upgrade_stigmata.combat_mode"),
        ).fetchone()
        assert row2 is not None and json.loads(row2[0]) == "全程平A"
        conn.close()

    def test_float_window_y_becomes_account_field(self, tmp_path):
        """float_window.y 提为账号 float_y，不落方案补丁。"""
        conn = connect(tmp_path / "mig.db")
        run_migration(conn, self._make_tree(tmp_path), None)
        acc = conn.execute("SELECT float_y FROM accounts WHERE nickname=?", ("善木木",)).fetchone()
        assert acc[0] == 500
        n = conn.execute("SELECT COUNT(*) FROM overrides WHERE path=?", ("base.float_window.y",)).fetchone()[0]
        assert n == 0
        conn.close()

    def test_report_lines_for_manual_check(self, tmp_path):
        """核对报告逐条对照（原文件键路径 → DB scope/path/value）。"""
        conn = connect(tmp_path / "mig2.db")
        _stats, report = run_migration(conn, self._make_tree(tmp_path), None)
        text = chr(10).join(report)
        assert "endless_善木木.toml:war3.bind_mode →" in text
        assert "profile:" in text and "war3.bind_mode" in text
        conn.close()

    def test_migration_idempotent(self, tmp_path):
        """幂等：重复跑不重复建方案。"""
        conn = connect(tmp_path / "mig3.db")
        data = self._make_tree(tmp_path)
        run_migration(conn, data, None)
        n1 = len(list_profiles(conn))
        stats2, _ = run_migration(conn, data, None)
        assert len(list_profiles(conn)) == n1 and stats2["variants"]["skipped"] == n1
        conn.close()

    def test_base_task_keys_not_migrated(self, tmp_path):
        """基任务出厂层键不进补丁。"""
        conn = connect(tmp_path / "mig4.db")
        run_migration(conn, self._make_tree(tmp_path), None)
        pid = conn.execute("SELECT id FROM profiles WHERE name=?", ("endless_single_善木木",)).fetchone()[0]
        rows = conn.execute("SELECT path FROM overrides WHERE scope=?", (f"profile:{pid}",)).fetchall()
        assert not any("wait_time" in r[0] or r[0].endswith(".name") for r in rows)
        conn.close()


# ==================== add-route-management 3.1 用户路线存储 ====================


class TestWorldFactStore:
    def test_world_fact_persists_across_reopen(self, tmp_path):
        db_file = tmp_path / "facts.db"
        c = connect(db_file)
        upsert_world_fact(c, "anchor", "endless.user_p01", {"name": "用户点", "coords": [10, 20]})
        c.close()

        reopened = connect(db_file)
        rows = list_world_facts(reopened)
        assert len(rows) == 1
        assert rows[0]["id"] == "endless.user_p01"
        assert rows[0]["payload"]["coords"] == [10, 20]
        assert rows[0]["source"] == "user"
        reopened.close()

    def test_system_fact_conflict_requires_explicit_fork(self, conn):
        payload = {"name": "fork点", "coords": [1, 2]}
        with _pytest.raises(ValueError, match="出厂只读事实冲突"):
            upsert_world_fact(conn, "anchor", "endless.endless_main_p01", payload)

        upsert_world_fact(conn, "anchor", "endless.endless_main_p01", payload, fork=True)
        row = list_world_facts(conn)[0]
        assert row["forked_from"] == "endless.endless_main_p01"

        # 已建立的 fork 副本后续正常编辑不需要重复声明 fork，也不会被误判为新增冲突。
        upsert_world_fact(conn, "anchor", "endless.endless_main_p01", {**payload, "coords": [3, 4]})
        assert list_world_facts(conn)[0]["payload"]["coords"] == [3, 4]

    def test_world_facts_export_import_roundtrip_and_conflict_choice(self, tmp_path):
        src = connect(tmp_path / "fact-src.db")
        upsert_world_fact(src, "anchor", "endless.backup_p01", {"name": "备份点", "coords": [5, 6]})
        data = export_data(src)
        assert data["world_facts"][0]["id"] == "endless.backup_p01"
        src.close()

        dst = connect(tmp_path / "fact-dst.db")
        report = import_data(dst, data)
        assert report["world_facts"]["imported"] == 1
        assert list_world_facts(dst)[0]["payload"]["coords"] == [5, 6]

        changed = json.loads(json.dumps(data, ensure_ascii=False))
        changed["world_facts"][0]["payload"]["coords"] = [7, 8]
        report = import_data(dst, changed, on_conflict=lambda *_args: "keep")
        assert report["world_facts"]["kept"] == 1
        assert list_world_facts(dst)[0]["payload"]["coords"] == [5, 6]
        report = import_data(dst, changed, on_conflict=lambda *_args: "import")
        assert report["world_facts"]["imported"] == 1
        assert list_world_facts(dst)[0]["payload"]["coords"] == [7, 8]
        dst.close()


class TestRouteStore:
    def test_fresh_schema_contains_routes_table(self, conn):
        """全新库经差量迁移后包含 routes 表与账号浮窗 X 坐标。"""
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "routes" in tables
        assert "world_facts" in tables
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 6

    def test_v2_to_current_migration_adds_routes_and_preserves_data(self, tmp_path):
        """既有 v2 用户库升级到当前版本：routes/float_x 新增，原账号数据保留。"""
        db_file = tmp_path / "routes-migration.db"
        c = sqlite3.connect(str(db_file))
        c.row_factory = sqlite3.Row
        init_schema(c)
        migrate_if_needed(c, db_file, target_version=2)
        c.execute("INSERT INTO accounts(nickname, float_y, note) VALUES (?, ?, ?)", ("旧号", 130, "升级前"))
        c.commit()
        c.close()

        upgraded = connect(db_file)
        assert upgraded.execute("PRAGMA user_version").fetchone()[0] == 6
        tables = {r[0] for r in upgraded.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "routes" in tables
        row = dict(
            upgraded.execute("SELECT nickname, float_x, float_y, note FROM accounts WHERE nickname='旧号'").fetchone()
        )
        assert row["nickname"] == "旧号" and row["float_y"] == 130 and row["note"] == "升级前"
        assert isinstance(row["float_x"], int)  # 旧的“自动靠右”迁移为等效绝对 X
        upgraded.close()

    def test_route_crud_roundtrip(self, conn):
        """路线 CRUD round-trip：嵌套 JSON 内容、中文与模板来源原样恢复。"""
        content = {
            "points": [
                {
                    "desc": "三点（入口到刷怪循环起点）",
                    "mini_coords": [302, 897],
                    "coords": [1482, 439],
                    "time": 3,
                    "walk_mode": 0,
                    "actions": [{"type": "skill", "skill": "相位作战"}],
                }
            ]
        }
        create_route(
            conn,
            "my_endless_route",
            "我的无尽路线",
            "execution",
            content,
        )

        row = get_route(conn, "my_endless_route")
        assert row is not None
        assert row["id"] == "my_endless_route"
        assert row["name"] == "我的无尽路线"
        assert row["type"] == "execution"
        assert "source_template_id" not in row
        assert row["content"] == content
        assert row["created_at"] and row["updated_at"]

        create_route(
            conn,
            "forest_city.custom",
            "自定义导航",
            "navigation",
            {"from": "forest_city.diana", "to": "forest_city.fishing_spot"},
        )
        assert [r["id"] for r in list_routes(conn, "execution")] == ["my_endless_route"]
        assert {r["id"] for r in list_routes(conn)} == {"my_endless_route", "forest_city.custom"}

        updated_content = {"points": [{"desc": "改后点", "mini_coords": [1, 2], "coords": [3, 4]}]}
        update_route(conn, "my_endless_route", name="改名后的路线", content=updated_content)
        row = get_route(conn, "my_endless_route")
        assert row["name"] == "改名后的路线"
        assert row["content"] == updated_content
        assert row["type"] == "execution"  # 类型创建后不可变

        delete_route(conn, "my_endless_route")
        assert get_route(conn, "my_endless_route") is None


# ==================== add-route-management 3.2 路线命名唯一性 ====================


class TestRouteNameUniqueness:
    def test_create_route_conflicting_system_id_or_name_rejected(self, conn):
        """创建用户路线时使用系统路线 id/显示名（含导航路线 id）均被拒绝。"""
        with pytest.raises(RouteNameConflictError, match="系统路线"):
            create_route(conn, "endless_main", "用户无尽", "execution", {"points": []})
        with pytest.raises(RouteNameConflictError, match="系统路线"):
            create_route(conn, "user_endless", "无尽主线", "execution", {"points": []})
        with pytest.raises(RouteNameConflictError, match="系统路线"):
            create_route(conn, "forest_city.menethil_waygate_to_diana", "用户导航", "navigation", {"points": []})
        assert list_routes(conn) == []

    def test_create_route_conflicting_other_user_route_rejected(self, conn):
        """用户路线之间 id 与显示名均全局唯一，错误为领域异常而非裸 SQLite 错误。"""
        create_route(conn, "route_one", "路线一", "execution", {"points": []})
        with pytest.raises(RouteNameConflictError, match="已被用户路线"):
            create_route(conn, "route_one", "另一个路线", "execution", {"points": []})
        with pytest.raises(RouteNameConflictError, match="已被用户路线"):
            create_route(conn, "route_two", "路线一", "execution", {"points": []})
        assert [r["id"] for r in list_routes(conn)] == ["route_one"]

    def test_rename_route_to_system_or_user_name_rejected(self, conn):
        """重命名用户路线时同样不得抢占系统路线或其他用户路线显示名。"""
        create_route(conn, "route_one", "路线一", "execution", {"points": []})
        create_route(conn, "route_two", "路线二", "execution", {"points": []})
        with pytest.raises(RouteNameConflictError, match="系统路线"):
            update_route(conn, "route_one", name="无尽主线")
        with pytest.raises(RouteNameConflictError, match="已被用户路线"):
            update_route(conn, "route_one", name="路线二")
        assert get_route(conn, "route_one")["name"] == "路线一"

    def test_existing_user_route_conflicting_new_system_route_fails_load(self, tmp_path):
        """升级撞名：旧库中原本合法的路线撞上当前系统路线时，打开用户库明确报错。"""
        db_file = tmp_path / "upgrade-route-conflict.db"
        old = connect(db_file)
        # 直接 SQL 模拟“旧版本创建时系统尚无 endless_main”的存量数据；
        # 不能走 create_route——新版本创建路径本就必须拒绝该撞名。
        old.execute(
            "INSERT INTO routes(id, name, type, content) VALUES (?, ?, ?, ?)",
            ("endless_main", "旧版用户无尽", "execution", '{"points": []}'),
        )
        old.commit()
        old.close()

        with pytest.raises(RouteNameConflictError) as excinfo:
            connect(db_file)
        message = str(excinfo.value)
        assert "用户路线命名冲突" in message
        assert "endless_main" in message
        assert "改名或删除" in message


# ==================== refactor-config-inheritance 7.x KK 路径迁移接线 ====================


class TestKkHotkeysPathMigrationWiring:
    def test_factory_migration_table_contains_v013_kk_inventory_slots(self):
        """出厂迁移表包含 v0.1.3：kk.inventory_slots → kk.hotkeys.inventory_slots。"""
        from GameBot.config.store.path_migrations import load_path_migrations

        entries = load_path_migrations()
        match = [e for e in entries if e.get("version") == "0.1.3"]
        assert match, "path_migrations.json 缺少 v0.1.3 迁移条目"
        assert match[0]["paths"]["kk.inventory_slots"] == "kk.hotkeys.inventory_slots"

    def test_connect_upgrading_to_v013_rewrites_kk_inventory_slots(self, tmp_path):
        """打开用户库时升级到 v0.1.3：旧快捷键补丁路径自动改写并更新 meta 版本。"""
        from GameBot.config.store.path_migrations import get_meta

        db_file = tmp_path / "path-migration.db"
        old = connect(db_file, app_version="0.1.2")
        upsert_override(old, "global", "kk.inventory_slots", {0: "num7"})
        old.close()

        upgraded = connect(db_file, app_version="0.1.3")
        paths = {o["path"]: o["value"] for o in list_overrides_for(upgraded)}
        assert "kk.inventory_slots" not in paths
        assert paths["kk.hotkeys.inventory_slots"] == {"0": "num7"}
        assert get_meta(upgraded, "app_version") == "0.1.3"
        upgraded.close()

    def test_v013_conflict_marks_old_patch_orphaned_without_overwrite(self, tmp_path):
        """目标路径已有同 scope 补丁时，被迁移补丁标 orphaned，不覆盖用户新补丁。"""
        db_file = tmp_path / "path-migration-conflict.db"
        old = connect(db_file, app_version="0.1.2")
        upsert_override(old, "global", "kk.inventory_slots", {0: "old"})
        upsert_override(old, "global", "kk.hotkeys.inventory_slots", {0: "new"})
        old.close()

        upgraded = connect(db_file, app_version="0.1.3")
        active = {o["path"]: o["value"] for o in list_overrides_for(upgraded)}
        assert active["kk.hotkeys.inventory_slots"] == {"0": "new"}
        orphans = list_orphaned_overrides(upgraded)
        assert any(o["scope"] == "global" and o["path"] == "kk.inventory_slots" for o in orphans)
        upgraded.close()

    def test_kk_bind_mode_patch_orphaned_for_ingame_task_not_deleted(self, conn):
        """局内任务闭包无完整 kk 后，kk.bind_mode 补丁校验失效但记录保留。"""
        upsert_override(conn, "task:others.fishing", "kk.bind_mode", "background")
        Config.reset()
        result, _prov, _events = load_task_with_profile(
            "war3.jiubing2.tasks.others.fishing",
            None,
            conn=conn,
            cfg=config,
        )
        assert "kk" not in result or "bind_mode" not in result.get("kk", {})
        orphans = list_orphaned_overrides(conn)
        assert any(o["scope"] == "task:others.fishing" and o["path"] == "kk.bind_mode" for o in orphans)

    def test_task_side_connect_can_skip_path_migration_writes(self, tmp_path):
        """任务进程只读语义：关闭路径迁移时不改写补丁路径，也不推进 meta 版本。"""
        from GameBot.config.store.path_migrations import get_meta

        db_file = tmp_path / "path-migration-readonly.db"
        old = connect(db_file, app_version="0.1.2")
        upsert_override(old, "global", "kk.inventory_slots", {0: "num7"})
        old.close()

        readonly = connect(db_file, app_version="0.1.3", migrate_paths=False)
        paths = {o["path"] for o in list_overrides_for(readonly)}
        assert "kk.inventory_slots" in paths
        assert "kk.hotkeys.inventory_slots" not in paths
        assert get_meta(readonly, "app_version") == "0.1.2"
        readonly.close()
