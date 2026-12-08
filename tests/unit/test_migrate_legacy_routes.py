"""旧配置迁移的路线实体化测试（6.1）。"""

import json

import pytest

from GameBot.config import config, get_task_view
from GameBot.config.migrate_legacy import migrate_user_configs
from GameBot.config.profiles import load_task_with_profile
from GameBot.config.store import connect, get_route

pytestmark = [pytest.mark.unit]


def test_user_configs_points_become_route_entity_and_reference_patch(tmp_path):
    points = [
        {"desc": "旧点1", "mini_coords": [1, 2], "coords": [3, 4], "time": 5, "walk_mode": 0},
        {"desc": "旧点2", "mini_coords": [5, 6], "coords": [7, 8], "time": 3, "walk_mode": 2},
    ]
    src = tmp_path / "user_configs.json"
    src.write_text(json.dumps({"endless.endless": {"points": points}}, ensure_ascii=False), encoding="utf-8")
    conn = connect(tmp_path / "user.db")
    report = []
    try:
        stats = migrate_user_configs(conn, src, report, dry_run=False)
        assert stats["patches"] == 1
        rows = conn.execute("SELECT scope, path, value FROM overrides").fetchall()
        assert len(rows) == 1
        scope, path, payload = rows[0]
        assert scope == "task:endless.endless"
        assert path == "war3.jiubing2.tasks.endless.endless_single.route"
        route_id = json.loads(payload)
        assert route_id.startswith("legacy_endless_")
        assert not path.endswith(".points")
        row = get_route(conn, route_id)
        assert row["type"] == "execution"
        stored_points = row["content"]["points"]
        assert all("coords" not in pt and "mini_coords" not in pt for pt in stored_points)
        assert [pt["anchor"] for pt in stored_points] == [
            f"endless.{route_id}_p01",
            f"endless.{route_id}_p02",
        ]
        fact_rows = conn.execute("SELECT id, payload FROM world_facts WHERE kind='anchor' ORDER BY id").fetchall()
        assert len(fact_rows) == 2
        first_payload = json.loads(fact_rows[0][1])
        assert first_payload["mini_coords"] == [1, 2] and first_payload["coords"] == [3, 4]
        assert any("用户路线" in line for line in report)

        # 迁移结果必须真实生效：route 补丁打在继承链原生持有节点，不能 orphaned。
        status = conn.execute("SELECT status FROM overrides WHERE path=?", (path,)).fetchone()[0]
        assert status == "active"
        merged, _prov, _events = load_task_with_profile(
            "war3.jiubing2.tasks.endless.endless", None, conn=conn, cfg=config
        )
        view = get_task_view(merged, "war3.jiubing2.tasks.endless.endless")
        assert view["route"] == route_id
        assert view["points"] == points
    finally:
        conn.close()


def test_user_configs_points_migration_idempotent_and_shared_by_content(tmp_path):
    points = [{"desc": "点", "coords": [1, 2], "time": 1}]
    src = tmp_path / "user_configs.json"
    src.write_text(json.dumps({"endless.endless": {"points": points}}, ensure_ascii=False), encoding="utf-8")
    conn = connect(tmp_path / "user.db")
    try:
        migrate_user_configs(conn, src, [], dry_run=False)
        first = conn.execute("SELECT value FROM overrides").fetchone()[0]
        migrate_user_configs(conn, src, [], dry_run=False)
        rows = conn.execute("SELECT path, value FROM overrides").fetchall()
        # upsert 同 scope+path 幂等；内容哈希同 id，不产生第二条用户路线
        assert len(rows) == 1 and rows[0][1] == first
        assert conn.execute("SELECT COUNT(*) FROM routes").fetchone()[0] == 1
    finally:
        conn.close()


def test_user_configs_route_scheme_becomes_system_route_reference(tmp_path):
    """旧 patrol route_scheme 不落死键，映射为阶段一系统路线引用。"""
    src = tmp_path / "user_configs.json"
    src.write_text(
        json.dumps({"others.patrol_loot": {"route_scheme": "strange_land_left"}}, ensure_ascii=False),
        encoding="utf-8",
    )
    conn = connect(tmp_path / "user.db")
    try:
        stats = migrate_user_configs(conn, src, [], dry_run=False)
        assert stats["patches"] == 1
        row = conn.execute("SELECT scope, path, value FROM overrides").fetchone()
        assert row[0] == "task:others.patrol_loot"
        assert row[1] == "war3.jiubing2.tasks.others.patrol_loot.route"
        assert json.loads(row[2]) == "patrol_strange_land_left"
        assert conn.execute("SELECT COUNT(*) FROM routes").fetchone()[0] == 0
    finally:
        conn.close()


def test_user_configs_custom_points_win_over_route_scheme(tmp_path):
    """旧语义用户 points 优先于预设；即使 JSON 中 points 先出现也保持该优先级。"""
    points = [{"desc": "自定义点", "coords": [1, 2], "time": 1}]
    src = tmp_path / "user_configs.json"
    src.write_text(
        json.dumps(
            {"others.patrol_loot": {"points": points, "route_scheme": "strange_land_right"}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    conn = connect(tmp_path / "user.db")
    try:
        migrate_user_configs(conn, src, [], dry_run=False)
        rows = conn.execute("SELECT path, value FROM overrides").fetchall()
        assert len(rows) == 1
        route_id = json.loads(rows[0][1])
        assert route_id.startswith("legacy_patrol_loot_")
        assert route_id != "patrol_strange_land_right"
        stored_point = get_route(conn, route_id)["content"]["points"][0]
        assert "coords" not in stored_point and stored_point["anchor"].endswith("_p01")
    finally:
        conn.close()


def test_user_configs_points_dry_run_writes_nothing(tmp_path):
    src = tmp_path / "user_configs.json"
    src.write_text(json.dumps({"endless.endless": {"points": []}}, ensure_ascii=False), encoding="utf-8")
    conn = connect(tmp_path / "user.db")
    try:
        stats = migrate_user_configs(conn, src, [], dry_run=True)
        assert stats["patches"] == 1
        assert conn.execute("SELECT COUNT(*) FROM overrides").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM routes").fetchone()[0] == 0
    finally:
        conn.close()
