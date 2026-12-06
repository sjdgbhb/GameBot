"""配置路径迁移表单元测试（含 0.2.0 任务 schema 规范化映射）。"""

import pytest

from GameBot.config.store.db import connect
from GameBot.config.store.path_migrations import get_meta
from GameBot.config.store.repo import list_orphaned_overrides, list_overrides_for, upsert_override

pytestmark = [pytest.mark.unit, pytest.mark.config]


def _active_paths(conn):
    orphaned_ids = {row["id"] for row in list_orphaned_overrides(conn)}
    return {row["path"]: row["value"] for row in list_overrides_for(conn) if row["id"] not in orphaned_ids}


def _upgrade_with_rows(tmp_path, rows):
    db_file = tmp_path / "path-migration.db"
    old = connect(db_file, app_version="0.1.2")
    for scope, path, value in rows:
        upsert_override(old, scope, path, value)
    old.close()
    return connect(db_file, app_version="0.2.0")


def test_task_schema_migration_rewrites_base_variant_suffix_and_orphans_deleted(tmp_path):
    conn = _upgrade_with_rows(
        tmp_path,
        [
            ("global", "war3.jiubing2.tasks.endless.endless.games", 8),
            ("global", "war3.jiubing2.tasks.atomic.swift_beast_玩家A.npc_walk_mode", 2),
            (
                "global",
                "war3.jiubing2.tasks.reputation.daily_reputation.blackstone.loop_interval_time",
                1.5,
            ),
            ("global", "war3.jiubing2.tasks.reputation.daily_reputation.blackstone.target_reputation", 100),
            ("global", "war3.jiubing2.tasks.atomic.swift_beast.combat_mode", "auto_attack"),
        ],
    )
    paths = _active_paths(conn)
    assert paths["war3.jiubing2.tasks.endless.endless.loop.count"] == 8
    assert paths["war3.jiubing2.tasks.atomic.swift_beast_玩家A.approach.walk_mode"] == 2
    assert paths["war3.jiubing2.tasks.reputation.daily_reputation.orchestration.blackstone.loop.interval"] == 1.5
    # 整表迁移保留子路径后缀；特殊的 loop_interval_time 必须先于整表规则生效
    assert paths["war3.jiubing2.tasks.reputation.daily_reputation.orchestration.blackstone.target_reputation"] == 100
    assert "war3.jiubing2.tasks.atomic.swift_beast.combat_mode" not in paths
    assert any(
        row["path"] == "war3.jiubing2.tasks.atomic.swift_beast.combat_mode" for row in list_orphaned_overrides(conn)
    )
    assert get_meta(conn, "app_version") == "0.2.0"
    conn.close()


def test_path_migration_conflict_marks_old_patch_orphaned(tmp_path):
    conn = _upgrade_with_rows(
        tmp_path,
        [
            ("global", "war3.jiubing2.tasks.others.fishing.max_times", 50),
            ("global", "war3.jiubing2.tasks.others.fishing.loop.count", 80),
        ],
    )
    paths = _active_paths(conn)
    assert paths["war3.jiubing2.tasks.others.fishing.loop.count"] == 80
    assert any(row["path"] == "war3.jiubing2.tasks.others.fishing.max_times" for row in list_orphaned_overrides(conn))
    conn.close()


def test_path_migration_is_applied_only_once(tmp_path):
    db_file = tmp_path / "path-migration-once.db"
    old = connect(db_file, app_version="0.1.2")
    upsert_override(old, "global", "war3.jiubing2.tasks.others.fishing.max_times", 50)
    old.close()

    upgraded = connect(db_file, app_version="0.2.0")
    assert "war3.jiubing2.tasks.others.fishing.loop.count" in _active_paths(upgraded)
    upgraded.close()

    # 再次打开不重复改写；手工追加的新 canonical 补丁保持原样
    upgraded = connect(db_file, app_version="0.2.0")
    upsert_override(upgraded, "global", "war3.jiubing2.tasks.others.fishing.loop.interval", 0.2)
    upgraded.close()
    upgraded = connect(db_file, app_version="0.2.0")
    paths = _active_paths(upgraded)
    assert paths["war3.jiubing2.tasks.others.fishing.loop.count"] == 50
    assert paths["war3.jiubing2.tasks.others.fishing.loop.interval"] == 0.2
    upgraded.close()
