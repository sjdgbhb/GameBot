"""配置库导出/导入备份 — 全量 JSON dump，导入合并 + 冲突逐条抉择。

语义约束（spec config-store）：
- 导入 SHALL 合并而非破坏现有数据，冲突时由调用方逐条抉择，不得静默覆盖；
- 方案 id 为库内自增主键，导入时一律重映射为新 id，并同步改写
  `profile:<旧id>` 作用域的补丁——备份文件可跨机移植；
- 冲突抉择回调 on_conflict(kind, key, existing, incoming) 返回
  'keep'（保留现有）或 'import'（使用导入值）；缺省回调一律 keep；
- 用户路线按 id 或显示名判冲突，import 时导入行完整替换冲突行。
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from ..route_names import load_system_route_index
from .repo import (
    ROUTE_TYPES,
    create_account,
    create_profile,
    create_route,
    delete_profile,
    list_accounts,
    list_profiles,
    list_routes,
    list_world_facts,
    replace_route,
    update_account,
    upsert_override,
    upsert_world_fact,
)

EXPORT_VERSION = 3

# 冲突抉择回调：('account'|'profile'|'override'|'route', key, 现有行, 导入行) -> 'keep'|'import'
ConflictFn = Callable[[str, str, dict, dict], str]


def _keep_all(_kind: str, _key: str, _existing: dict, _incoming: dict) -> str:
    return "keep"


def export_data(conn: sqlite3.Connection) -> dict:
    """全量导出账号/方案/补丁/用户路线为可 JSON 序列化字典。"""
    rows = conn.execute("SELECT id, scope, path, value, status, updated_at FROM overrides ORDER BY id").fetchall()
    overrides = []
    for r in rows:
        d = dict(r)
        try:
            d["value"] = json.loads(d["value"])
        except (json.JSONDecodeError, TypeError):
            pass
        overrides.append(d)
    return {
        "version": EXPORT_VERSION,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "accounts": list_accounts(conn),
        "profiles": list_profiles(conn),
        "overrides": overrides,
        "routes": list_routes(conn),
        "world_facts": list_world_facts(conn),
    }


def export_to_file(conn: sqlite3.Connection, path: Path) -> Path:
    """导出为单个 JSON 备份文件。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(export_data(conn), ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def load_backup_file(path: Path) -> dict:
    """读取备份文件并做基本格式校验。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "accounts" not in data or "profiles" not in data:
        raise ValueError(f"不是有效的 GameBot 配置备份文件: {path}")
    return data


def import_data(
    conn: sqlite3.Connection,
    data: dict,
    on_conflict: Optional[ConflictFn] = None,
) -> dict:
    """把备份数据合并进当前库，返回逐类统计报告。

    冲突判定：
    - 账号：同 nickname；
    - 方案：同 (name, task, account)——keep 跳过该方案及其全部方案级补丁，
      import 删除现有方案（连带其补丁）后以导入内容重建；
    - 补丁：同 (scope, path)——profile 作用域先按新 id 重映射再判定；
    - 用户路线：同 id 或同显示名。
    """
    decide = on_conflict or _keep_all
    report = {
        "accounts": {"imported": 0, "kept": 0, "conflicts": []},
        "profiles": {"imported": 0, "kept": 0, "conflicts": []},
        "overrides": {"imported": 0, "kept": 0, "conflicts": []},
        "routes": {"imported": 0, "kept": 0, "conflicts": []},
        "world_facts": {"imported": 0, "kept": 0, "conflicts": []},
        "warnings": [],
    }

    # ── 账号 ──
    existing_accounts = {a["nickname"] for a in list_accounts(conn)}
    for acc in data.get("accounts", []):
        nick = acc.get("nickname", "")
        if not nick:
            report["warnings"].append("跳过无昵称的账号记录")
            continue
        if nick in existing_accounts:
            choice = decide("account", nick, {"nickname": nick}, acc)
            report["accounts"]["conflicts"].append({"key": nick, "choice": choice})
            if choice == "import":
                update_account(conn, nick, float_x=acc.get("float_x"), float_y=acc.get("float_y"), note=acc.get("note"))
                report["accounts"]["imported"] += 1
            else:
                report["accounts"]["kept"] += 1
        else:
            create_account(
                conn, nick, float_y=acc.get("float_y", 100), note=acc.get("note", ""), float_x=acc.get("float_x")
            )
            existing_accounts.add(nick)
            report["accounts"]["imported"] += 1

    # ── 方案（id 重映射）──
    existing_profiles = list_profiles(conn)
    by_natural_key = {(p["name"], p["task"], p["account"]): p for p in existing_profiles}
    id_map: dict[int, int] = {}  # 备份内旧 id → 本库新 id
    skipped_profiles: set[int] = set()
    for prof in data.get("profiles", []):
        old_id = prof.get("id")
        key = (prof.get("name", ""), prof.get("task", ""), prof.get("account", ""))
        if prof.get("account") not in existing_accounts:
            report["warnings"].append(f"方案「{key[0]}」引用不存在的账号「{key[2]}」，已跳过")
            if old_id is not None:
                skipped_profiles.add(old_id)
            continue
        clash = by_natural_key.get(key)
        if clash is not None:
            choice = decide("profile", key[0], clash, prof)
            report["profiles"]["conflicts"].append({"key": key[0], "choice": choice})
            if choice == "import":
                delete_profile(conn, clash["id"])
            else:
                if old_id is not None:
                    skipped_profiles.add(old_id)
                report["profiles"]["kept"] += 1
                continue
        new_id = create_profile(conn, key[0], key[1], key[2], prof.get("hero", ""))
        if old_id is not None:
            id_map[old_id] = new_id
        report["profiles"]["imported"] += 1

    # ── 用户路线（id 或显示名冲突时逐条抉择）──
    system_routes = load_system_route_index()  # 同一次导入使用同一出厂路线快照
    for rt in data.get("routes", []):
        rid = rt.get("id", "")
        name = rt.get("name", "")
        rtype = rt.get("type", "")
        if not rid or not name or rtype not in ROUTE_TYPES or "content" not in rt:
            report["warnings"].append(f"跳过残缺或类型非法的路线记录: {rt!r}")
            continue
        try:
            json.dumps(rt["content"], ensure_ascii=False)
        except (TypeError, ValueError):
            report["warnings"].append(f"跳过内容不可 JSON 序列化的路线: {rid}")
            continue

        conflicts = [r for r in list_routes(conn) if r["id"] == rid or r["name"] == name]
        if conflicts:
            choice = decide("route", rid, conflicts[0], rt)
            report["routes"]["conflicts"].append({"key": rid, "choice": choice})
            if choice != "import":
                report["routes"]["kept"] += 1
                continue
            # id 与显示名都是唯一约束；单条 INSERT OR REPLACE 原子替换全部冲突行
            replace_route(conn, rid, name, rtype, rt["content"], system_routes=system_routes)
        else:
            create_route(conn, rid, name, rtype, rt["content"], system_routes=system_routes)
        report["routes"]["imported"] += 1

    # ── 用户层世界事实（kind+id 冲突逐条抉择）──
    existing_facts = {(f["kind"], f["id"]): f for f in list_world_facts(conn)}
    for fact in data.get("world_facts", []):
        kind = fact.get("kind", "")
        fid = fact.get("id", "")
        if kind not in {"anchor", "movement_fact"} or not fid or "payload" not in fact:
            report["warnings"].append(f"跳过残缺或类型非法的世界事实记录: {fact!r}")
            continue
        incoming = {
            "kind": kind,
            "id": fid,
            "payload": fact.get("payload"),
            "source": fact.get("source", "user"),
            "forked_from": fact.get("forked_from"),
        }
        existing = existing_facts.get((kind, fid))
        if existing is not None:
            choice = decide("world_fact", fid, existing, incoming)
            report["world_facts"]["conflicts"].append({"key": fid, "choice": choice})
            if choice != "import":
                report["world_facts"]["kept"] += 1
                continue
        try:
            upsert_world_fact(
                conn,
                kind,
                fid,
                incoming["payload"],
                source=incoming["source"],
                forked_from=incoming["forked_from"],
                fork=incoming["forked_from"] == fid,
            )
        except ValueError as e:
            report["warnings"].append(f"跳过世界事实 {fid}: {e}")
            continue
        existing_facts[(kind, fid)] = incoming
        report["world_facts"]["imported"] += 1

    # ── 补丁（profile 作用域重映射后按 scope+path 判冲突）──
    for ov in data.get("overrides", []):
        scope = ov.get("scope", "")
        path = ov.get("path", "")
        if not scope or not path:
            report["warnings"].append(f"跳过残缺补丁记录: {ov!r}")
            continue
        if scope.startswith("profile:"):
            try:
                old_pid = int(scope.split(":", 1)[1])
            except ValueError:
                report["warnings"].append(f"跳过作用域非法的补丁: {scope}")
                continue
            if old_pid in skipped_profiles:
                continue  # 所属方案被跳过，补丁随方案放弃
            new_pid = id_map.get(old_pid)
            if new_pid is None:
                report["warnings"].append(f"补丁 {scope}/{path} 引用的方案未导入，已跳过")
                continue
            scope = f"profile:{new_pid}"
        row = conn.execute("SELECT id, value FROM overrides WHERE scope = ? AND path = ?", (scope, path)).fetchone()
        if row is not None:
            existing = {"scope": scope, "path": path, "value": row["value"]}
            choice = decide("override", f"{scope} {path}", existing, ov)
            report["overrides"]["conflicts"].append({"key": f"{scope} {path}", "choice": choice})
            if choice == "import":
                upsert_override(conn, scope, path, ov.get("value"))
                report["overrides"]["imported"] += 1
            else:
                report["overrides"]["kept"] += 1
        else:
            upsert_override(conn, scope, path, ov.get("value"))
            report["overrides"]["imported"] += 1

    return report


def import_from_file(
    conn: sqlite3.Connection,
    path: Path,
    on_conflict: Optional[ConflictFn] = None,
) -> dict:
    """从备份文件导入，返回统计报告。"""
    return import_data(conn, load_backup_file(path), on_conflict)
