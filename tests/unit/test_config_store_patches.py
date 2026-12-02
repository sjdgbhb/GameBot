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
        result, prov, _events = load_task_with_profile(TASK, None, conn=None, cfg=config)
        assert result["war3"]["jiubing2"]["command"]["task_query"] == "-rw"
        assert result["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["games"] == 8

    def test_patch_applied_with_provenance(self, conn, profile_ctx):
        Config.reset()
        _pid, profile = profile_ctx
        upsert_override(conn, "global", P_TQ, "-task")
        upsert_override(conn, f"profile:{profile['id']}", P_GAMES, 20)
        result, prov, _events = load_task_with_profile(TASK, profile, conn=conn, cfg=config)
        assert result["war3"]["jiubing2"]["command"]["task_query"] == "-task"
        assert prov[P_TQ][-1] == "<补丁:global>"
        assert prov[P_TQ][0] == "war3.jiubing2"  # TOML 来源在前
        assert result["war3"]["jiubing2"]["tasks"]["endless"]["endless"]["games"] == 20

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
from GameBot.config.store.repo import delete_account, get_profile, list_overrides_for


class TestMigrationFramework:
    def test_v1_to_v2_migration(self, tmp_path):
        """模拟 v1→v2 迁移：数据保留且版本号更新。"""
        db_file = tmp_path / "mig.db"
        c = connect(db_file)
        create_account(c, "迁移号")
        c.close()

        # 重开并注入模拟 v2 迁移（加列）
        c = sqlite3.connect(str(db_file))
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")

        def v3_add_column(conn):
            conn.execute("ALTER TABLE accounts ADD COLUMN test_col TEXT DEFAULT 'v3'")

        ran = migrate_if_needed(c, db_file, migrations={3: v3_add_column}, target_version=3)
        assert ran is True
        assert c.execute("PRAGMA user_version").fetchone()[0] == 3
        row = c.execute("SELECT nickname, test_col FROM accounts WHERE nickname='迁移号'").fetchone()
        assert row is not None and row["test_col"] == "v3"  # 数据保留
        c.close()
        # 备份文件已生成（迁移前版本为 v2）
        assert list(tmp_path.glob("mig.db.bak-v2-*"))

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
            migrate_if_needed(c, db_file, migrations={3: bad_migration}, target_version=3)
        assert ".bak-v2-" in str(exc.value)  # 消息含备份位置
        # 原库恢复：数据在、版本号仍是 2
        c2 = sqlite3.connect(str(db_file))
        assert c2.execute("PRAGMA user_version").fetchone()[0] == 2
        assert c2.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 1
        c2.close()

    def test_no_migration_when_current(self, tmp_path):
        db_file = tmp_path / "cur.db"
        c = connect(db_file)
        assert migrate_if_needed(c, db_file) is False  # 版本已最新，无迁移
        c.close()


class TestCrudCompletion:
    def test_account_crud_roundtrip(self, conn):
        create_account(conn, "号甲", float_y=120, note="主号")
        assert get_account(conn, "号甲") == {"nickname": "号甲", "float_y": 120, "note": "主号"}
        update_account(conn, "号甲", float_y=200)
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
        pid = self._seed(src)
        data = export_data(src)
        assert data["version"] == 1 and len(data["accounts"]) == 1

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
        src.close(); dst.close()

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
        """build_layer_chain：TOML 层与补丁层按写入顺序完整（含各层原始值）。"""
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
        # task_query 在 jiubing2.toml 定义，应至少有一层 TOML 写入事件
        layers = build_layer_chain(events, P_TQ)
        assert len(layers) >= 1
        assert layers[0]["source"].startswith("war3.jiubing2")
        assert layers[-1]["value"] == "-rw"

    def test_patch_events_append_after_toml(self, conn, profile_ctx):
        """补丁层事件追加在 TOML 层之后，来源链完整可查。"""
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
        assert chain[0]["value"] == "-rw"  # TOML 层原始值可查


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
        mig = self._write_migrations(tmp_path, [
            {"version": "0.2.0", "paths": {"a.old": "a.new"}}
        ])
        report = apply_path_migrations(conn, "0.2.0", mig)
        assert report["rewritten"] == 2
        paths = {o["path"]: o["value"] for o in list_overrides_for(conn)}
        assert paths.get("a.new") == 42
        assert paths.get("a.new.sub") == "x"
        assert "a.old" not in paths

    def test_null_marks_orphaned(self, conn, tmp_path):
        """null 删除标记：补丁标记 orphaned 而非删除。"""
        upsert_override(conn, "global", "gone.field", 1)
        mig = self._write_migrations(tmp_path, [
            {"version": "0.2.0", "paths": {"gone.field": None}}
        ])
        report = apply_path_migrations(conn, "0.2.0", mig)
        assert report["orphaned"] == 1
        orphans = list_orphaned_overrides(conn)
        assert len(orphans) == 1 and orphans[0]["path"] == "gone.field"  # 记录保留

    def test_no_migration_entry_stays(self, conn, tmp_path):
        """无迁移条目的路径不动；已应用过的版本不重复应用。"""
        upsert_override(conn, "global", "untouched.path", 3)
        mig = self._write_migrations(tmp_path, [
            {"version": "0.2.0", "paths": {"other.path": "other.new"}}
        ])
        report = apply_path_migrations(conn, "0.2.0", mig)
        assert report["rewritten"] == 0
        assert list_overrides_for(conn)[0]["path"] == "untouched.path"
        # 再次启动：版本已记录，不重复应用
        report2 = apply_path_migrations(conn, "0.2.0", mig)
        assert report2["applied_versions"] == []

    def test_differential_by_version(self, conn, tmp_path):
        """按 DB 记录版本差量应用：只跑 (stored, app] 区间条目。"""
        upsert_override(conn, "global", "v1.path", 1)
        mig = self._write_migrations(tmp_path, [
            {"version": "0.1.0", "paths": {"ancient.path": "ancient.new"}},
            {"version": "0.2.0", "paths": {"v1.path": "v2.path"}},
        ])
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
        mig = self._write_migrations(tmp_path, [
            {"version": "0.2.0", "paths": {"a.old": "a.new"}}
        ])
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
        w(f"{T}/endless/endless.toml", 'extends = []' + chr(10) + '[this]' + chr(10) + 'name = "多局无尽"' + chr(10) + 'games = 8' + chr(10) + '[task]' + chr(10) + 'wait_time = 180' + chr(10))
        w(f"{T}/endless/endless_single.toml", 'extends = []' + chr(10) + '[this]' + chr(10) + 'name = "单局无尽"' + chr(10))
        w(f"{T}/endless/endless_善木木.toml", 'extends = ["war3.jiubing2.tasks.endless.endless"]' + chr(10) + '[base.float_window]' + chr(10) + 'y = 500' + chr(10) + '[this]' + chr(10) + 'games = 16' + chr(10) + 'target_player = "善木木"' + chr(10) + '[war3]' + chr(10) + 'bind_mode = "background"' + chr(10))
        w(f"{T}/endless/endless_single_善木木.toml", 'extends = ["war3.jiubing2.tasks.endless.endless_single"]' + chr(10) + '[this]' + chr(10) + 'target_player = "善木木"' + chr(10))
        w(f"{T}/others/upgrade_stigmata.toml", 'extends = []' + chr(10) + '[this]' + chr(10) + 'name = "升级圣痕"' + chr(10))
        w(f"{T}/others/upgrade_stigmata_shaman.toml", 'extends = ["war3.jiubing2.tasks.others.upgrade_stigmata"]' + chr(10) + '[this]' + chr(10) + 'combat_mode = "全程平A"' + chr(10))
        w(f"{T}/others/upgrade_stigmata_shaman_岁月神偷.toml", 'extends = ["war3.jiubing2.tasks.others.upgrade_stigmata_shaman"]' + chr(10) + '[this]' + chr(10) + 'target_player = "岁月神偷"' + chr(10))
        return tmp_path / "data"

    def test_migration_accounts_profiles_patches(self, tmp_path):
        """账号/方案/补丁生成且抽查一致。"""
        conn = connect(tmp_path / "mig.db")
        stats, _report = run_migration(conn, self._make_tree(tmp_path), None)
        nicks = {a["nickname"] for a in conn.execute("SELECT nickname FROM accounts").fetchall()}
        assert nicks == {"善木木", "岁月神偷"}
        profiles = {p[0]: (p[1], p[2], p[3]) for p in conn.execute("SELECT name, task, account, hero FROM profiles").fetchall()}
        assert profiles["endless_善木木"][0] == "endless.endless"
        assert profiles["endless_single_善木木"][0] == "endless.endless_single"  # 最长基匹配
        assert profiles["upgrade_stigmata_shaman_岁月神偷"][0] == "others.upgrade_stigmata"
        assert profiles["upgrade_stigmata_shaman_岁月神偷"][2] == "shaman"  # 英雄入列
        pid = conn.execute("SELECT id FROM profiles WHERE name=?", ("endless_善木木",)).fetchone()[0]
        row = conn.execute("SELECT value FROM overrides WHERE scope=? AND path=?",
            (f"profile:{pid}", "war3.jiubing2.tasks.endless.endless.games")).fetchone()
        assert row is not None and json.loads(row[0]) == 16
        pid2 = conn.execute("SELECT id FROM profiles WHERE name=?", ("upgrade_stigmata_shaman_岁月神偷",)).fetchone()[0]
        row2 = conn.execute("SELECT value FROM overrides WHERE scope=? AND path=?",
            (f"profile:{pid2}", "war3.jiubing2.tasks.others.upgrade_stigmata.combat_mode")).fetchone()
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
