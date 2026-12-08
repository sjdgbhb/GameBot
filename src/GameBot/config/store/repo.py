"""用户配置库 CRUD — 账号/方案/补丁的读写封装。

scope 编码约定（字符串而非多列，扩展新维度不改表结构）：
- 'global'               全局，所有任务生效
- 'task:<task>'          任务级，如 'task:endless.endless'
- 'account:<nickname>'   账号级，该账号所有方案生效
- 'profile:<id>'         方案级，最具体，优先级最高
"""

import json
import re
import sqlite3
from typing import Any, Optional

from ..route_names import (
    assert_no_system_route_conflict,
    assert_route_identity_available,
    load_system_route_index,
)

# ------------------------------ 账号 ------------------------------


def create_account(
    conn: sqlite3.Connection,
    nickname: str,
    float_y: int = 100,
    note: str = "",
    float_x: Optional[int] = None,
) -> None:
    if float_x is None:
        from .db import _default_float_x

        float_x = _default_float_x()
    conn.execute(
        "INSERT INTO accounts(nickname, float_x, float_y, note) VALUES (?, ?, ?, ?)",
        (nickname, float_x, float_y, note),
    )
    conn.commit()


def list_accounts(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT nickname, float_x, float_y, note FROM accounts ORDER BY nickname").fetchall()
    return [dict(r) for r in rows]


def get_account(conn: sqlite3.Connection, nickname: str) -> Optional[dict]:
    row = conn.execute(
        "SELECT nickname, float_x, float_y, note FROM accounts WHERE nickname = ?", (nickname,)
    ).fetchone()
    return dict(row) if row else None


def update_account(
    conn: sqlite3.Connection,
    nickname: str,
    float_y: Optional[int] = None,
    note: Optional[str] = None,
    float_x: Optional[int] = None,
) -> None:
    """更新账号属性（None 字段不动）。"""
    if float_x is not None:
        conn.execute("UPDATE accounts SET float_x = ? WHERE nickname = ?", (float_x, nickname))
    if float_y is not None:
        conn.execute("UPDATE accounts SET float_y = ? WHERE nickname = ?", (float_y, nickname))
    if note is not None:
        conn.execute("UPDATE accounts SET note = ? WHERE nickname = ?", (note, nickname))
    conn.commit()


def delete_account(conn: sqlite3.Connection, nickname: str) -> None:
    # 方案靠外键级联删除，但方案级补丁是字符串 scope 引用、无级联——
    # 须先按该账号全部方案 id 显式清理，否则残留无主补丁
    profile_ids = [r[0] for r in conn.execute("SELECT id FROM profiles WHERE account = ?", (nickname,)).fetchall()]
    for pid in profile_ids:
        conn.execute("DELETE FROM overrides WHERE scope = ?", (f"profile:{pid}",))
    conn.execute("DELETE FROM accounts WHERE nickname = ?", (nickname,))
    # 账号级补丁一并清理
    conn.execute("DELETE FROM overrides WHERE scope = ?", (f"account:{nickname}",))
    conn.commit()


# ------------------------------ 方案 ------------------------------


def create_profile(conn: sqlite3.Connection, name: str, task: str, account: str, hero: str = "") -> int:
    cur = conn.execute(
        "INSERT INTO profiles(name, task, account, hero) VALUES (?, ?, ?, ?)",
        (name, task, account, hero),
    )
    conn.commit()
    return cur.lastrowid


def copy_profile(conn: sqlite3.Connection, profile_id: int, new_name: str) -> int:
    """复制方案及其全部 profile 级补丁。"""
    row = conn.execute("SELECT task, account, hero FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    if row is None:
        raise KeyError(f"方案不存在: {profile_id}")
    new_id = create_profile(conn, new_name, row["task"], row["account"], row["hero"])
    rows = conn.execute("SELECT path, value FROM overrides WHERE scope = ?", (f"profile:{profile_id}",)).fetchall()
    for r in rows:
        conn.execute(
            "INSERT INTO overrides(scope, path, value) VALUES (?, ?, ?)",
            (f"profile:{new_id}", r["path"], r["value"]),
        )
    conn.commit()
    return new_id


def list_profiles(conn: sqlite3.Connection, task: Optional[str] = None) -> list[dict]:
    sql = "SELECT id, name, task, account, hero, enabled, created_at FROM profiles"
    args: tuple = ()
    if task:
        sql += " WHERE task = ?"
        args = (task,)
    sql += " ORDER BY id"
    return [dict(r) for r in conn.execute(sql, args).fetchall()]


def get_profile(conn: sqlite3.Connection, profile_id: int) -> Optional[dict]:
    row = conn.execute(
        "SELECT id, name, task, account, hero, enabled, created_at FROM profiles WHERE id = ?",
        (profile_id,),
    ).fetchone()
    return dict(row) if row else None


def update_profile(
    conn: sqlite3.Connection,
    profile_id: int,
    name: Optional[str] = None,
    hero: Optional[str] = None,
    account: Optional[str] = None,
    enabled: Optional[bool] = None,
) -> None:
    """更新方案字段（None 字段不动）。"""
    if name is not None:
        conn.execute("UPDATE profiles SET name = ? WHERE id = ?", (name, profile_id))
    if hero is not None:
        conn.execute("UPDATE profiles SET hero = ? WHERE id = ?", (hero, profile_id))
    if account is not None:
        conn.execute("UPDATE profiles SET account = ? WHERE id = ?", (account, profile_id))
    if enabled is not None:
        conn.execute("UPDATE profiles SET enabled = ? WHERE id = ?", (1 if enabled else 0, profile_id))
    conn.commit()


def update_profile_hero(conn: sqlite3.Connection, profile_id: int, hero: str) -> None:
    update_profile(conn, profile_id, hero=hero)


def delete_profile(conn: sqlite3.Connection, profile_id: int) -> None:
    conn.execute("DELETE FROM profiles WHERE id = ?", (profile_id,))
    conn.execute("DELETE FROM overrides WHERE scope = ?", (f"profile:{profile_id}",))
    conn.commit()


# ------------------------------ 补丁 ------------------------------


def upsert_override(conn: sqlite3.Connection, scope: str, path: str, value: Any) -> None:
    """写入补丁（同 scope+path 覆盖）；重新写入时复位为 active。"""
    payload = json.dumps(value, ensure_ascii=False)
    conn.execute(
        """INSERT INTO overrides(scope, path, value, status, updated_at)
           VALUES (?, ?, ?, 'active', datetime('now', 'localtime'))
           ON CONFLICT(scope, path)
           DO UPDATE SET value = excluded.value, status = 'active',
                         updated_at = excluded.updated_at""",
        (scope, path, payload),
    )
    conn.commit()


def delete_override(conn: sqlite3.Connection, scope: str, path: str) -> None:
    conn.execute("DELETE FROM overrides WHERE scope = ? AND path = ?", (scope, path))
    conn.commit()


def delete_override_by_id(conn: sqlite3.Connection, override_id: int) -> None:
    conn.execute("DELETE FROM overrides WHERE id = ?", (override_id,))
    conn.commit()


def _decode(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["value"] = json.loads(d["value"])
    except (json.JSONDecodeError, TypeError):
        pass  # 损坏数据原样返回，交由校验层标记失效
    return d


def list_overrides_for(
    conn: sqlite3.Connection,
    task: Optional[str] = None,
    account: Optional[str] = None,
    profile_id: Optional[int] = None,
) -> list[dict]:
    """取与上下文相关的全部补丁（global 必含，其余按提供的维度）。"""
    scopes = ["'global'"]
    args: list[Any] = []
    if task:
        scopes.append("?")
        args.append(f"task:{task}")
    if account:
        scopes.append("?")
        args.append(f"account:{account}")
    if profile_id is not None:
        scopes.append("?")
        args.append(f"profile:{profile_id}")
    sql = f"SELECT id, scope, path, value, status, updated_at FROM overrides WHERE scope IN ({','.join(scopes)})"
    rows = conn.execute(sql, args).fetchall()
    return [_decode(r) for r in rows]


def list_orphaned_overrides(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT id, scope, path, value, status, updated_at FROM overrides WHERE status = 'orphaned'"
    ).fetchall()
    return [_decode(r) for r in rows]


def mark_orphaned(conn: sqlite3.Connection, override_id: int, orphaned: bool = True) -> None:
    conn.execute(
        "UPDATE overrides SET status = ? WHERE id = ?",
        ("orphaned" if orphaned else "active", override_id),
    )
    conn.commit()


# ------------------------------ 用户路线 ------------------------------

ROUTE_TYPES = {"execution", "navigation"}
_ROUTE_SEGMENT_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def validate_route_id_format(route_type: str, route_id: str) -> None:
    """路线 id 结构校验。

    执行路线必须是可以被任务 `route` 引用的单段 id；导航路线由 EntityRegistry
    按 `<场景>.<路线id>` 拆段合并。非法 id 一旦入库会让后续注册表构建失败，
    因此在写库边界拒绝，而不是等到运行期爆炸。
    """
    if route_type == "execution":
        if not _ROUTE_SEGMENT_RE.fullmatch(route_id or ""):
            raise ValueError(f"执行路线 id 须为小写 ASCII 单段标识符，实际: {route_id!r}")
    elif route_type == "navigation":
        parts = (route_id or "").split(".")
        if len(parts) != 2 or not all(_ROUTE_SEGMENT_RE.fullmatch(p) for p in parts):
            raise ValueError(f"导航路线 id 须为 '<场景>.<路线id>' 小写 ASCII 点分格式，实际: {route_id!r}")


def create_route(
    conn: sqlite3.Connection,
    route_id: str,
    name: str,
    route_type: str,
    content: Any,
    *,
    system_routes: Optional[dict] = None,
) -> None:
    """创建用户路线。content 为可 JSON 序列化的路线内容 blob。"""
    if route_type not in ROUTE_TYPES:
        raise ValueError(f"非法路线类型: {route_type!r}")
    validate_route_id_format(route_type, route_id)
    assert_route_identity_available(conn, route_id, name, system_routes=system_routes)
    payload = json.dumps(content, ensure_ascii=False)
    conn.execute(
        """INSERT INTO routes(id, name, type, content)
           VALUES (?, ?, ?, ?)""",
        (route_id, name, route_type, payload),
    )
    conn.commit()


def replace_route(
    conn: sqlite3.Connection,
    route_id: str,
    name: str,
    route_type: str,
    content: Any,
    *,
    system_routes: Optional[dict] = None,
) -> None:
    """用导入行原子替换同 id/同显示名的冲突路线。"""
    if route_type not in ROUTE_TYPES:
        raise ValueError(f"非法路线类型: {route_type!r}")
    validate_route_id_format(route_type, route_id)
    index = load_system_route_index() if system_routes is None else system_routes
    assert_no_system_route_conflict(route_id, name, index)
    payload = json.dumps(content, ensure_ascii=False)
    conn.execute(
        """INSERT OR REPLACE INTO routes(id, name, type, content)
           VALUES (?, ?, ?, ?)""",
        (route_id, name, route_type, payload),
    )
    conn.commit()


def _decode_route(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["content"] = json.loads(d["content"])
    except (json.JSONDecodeError, TypeError):
        pass  # 损坏数据原样返回，交由上层校验处理
    return d


def list_routes(conn: sqlite3.Connection, route_type: Optional[str] = None) -> list[dict]:
    sql = "SELECT id, name, type, content, created_at, updated_at FROM routes"
    args: tuple = ()
    if route_type:
        sql += " WHERE type = ?"
        args = (route_type,)
    sql += " ORDER BY type, id"
    return [_decode_route(r) for r in conn.execute(sql, args).fetchall()]


def get_route(conn: sqlite3.Connection, route_id: str) -> Optional[dict]:
    row = conn.execute(
        """SELECT id, name, type, content, created_at, updated_at
           FROM routes WHERE id = ?""",
        (route_id,),
    ).fetchone()
    return _decode_route(row) if row else None


def update_route(
    conn: sqlite3.Connection,
    route_id: str,
    name: Optional[str] = None,
    content: Any = None,
    *,
    system_routes: Optional[dict] = None,
) -> None:
    """更新用户路线显示名或内容（None 字段不动）；路线类型创建后不可变。"""
    if name is not None:
        assert_route_identity_available(
            conn,
            route_id,
            name,
            system_routes=system_routes,
            exclude_id=route_id,
        )
        conn.execute(
            "UPDATE routes SET name = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
            (name, route_id),
        )
    if content is not None:
        payload = json.dumps(content, ensure_ascii=False)
        conn.execute(
            "UPDATE routes SET content = ?, updated_at = datetime('now', 'localtime') WHERE id = ?",
            (payload, route_id),
        )
    conn.commit()


def delete_route(conn: sqlite3.Connection, route_id: str) -> None:
    conn.execute("DELETE FROM routes WHERE id = ?", (route_id,))
    conn.commit()


# ------------------------------ 用户层世界事实 ------------------------------


def _decode_fact(row: sqlite3.Row) -> dict:
    d = dict(row)
    try:
        d["payload"] = json.loads(d["payload"])
    except (json.JSONDecodeError, TypeError):
        pass
    return d


def upsert_world_fact(
    conn: sqlite3.Connection,
    kind: str,
    fact_id: str,
    payload: Any,
    *,
    source: str = "user",
    forked_from: Optional[str] = None,
    fork: bool = False,
    system_facts: Optional[dict] = None,
) -> None:
    """写入用户层世界事实（anchor/movement_fact），同 kind+id 覆盖。"""
    if kind not in {"anchor", "movement_fact"}:
        raise ValueError(f"非法世界事实类型: {kind!r}")
    if not isinstance(fact_id, str) or "." not in fact_id:
        raise ValueError(f"世界事实 id 须为 '<场景>.<事实>' 点分格式，实际: {fact_id!r}")
    namespace = fact_id.split(".", 1)[0]
    from ..world_fact_names import assert_world_fact_identity_available

    forked_from = assert_world_fact_identity_available(
        conn,
        kind,
        fact_id,
        fork=fork,
        forked_from=forked_from,
        system_facts=system_facts,
    )
    body = json.dumps(payload, ensure_ascii=False)
    conn.execute(
        """INSERT INTO world_facts(kind, id, namespace, payload, source, forked_from, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
           ON CONFLICT(kind, id)
           DO UPDATE SET namespace=excluded.namespace, payload=excluded.payload,
                         source=excluded.source, forked_from=excluded.forked_from,
                         updated_at=excluded.updated_at""",
        (kind, fact_id, namespace, body, source, forked_from),
    )
    conn.commit()


def list_world_facts(conn: sqlite3.Connection, kind: Optional[str] = None) -> list[dict]:
    sql = "SELECT kind, id, namespace, payload, source, forked_from, created_at, updated_at FROM world_facts"
    args: tuple = ()
    if kind:
        sql += " WHERE kind = ?"
        args = (kind,)
    sql += " ORDER BY kind, id"
    return [_decode_fact(r) for r in conn.execute(sql, args).fetchall()]


def get_world_fact(conn: sqlite3.Connection, kind: str, fact_id: str) -> Optional[dict]:
    row = conn.execute(
        """SELECT kind, id, namespace, payload, source, forked_from, created_at, updated_at
           FROM world_facts WHERE kind = ? AND id = ?""",
        (kind, fact_id),
    ).fetchone()
    return _decode_fact(row) if row else None


def delete_world_fact(conn: sqlite3.Connection, kind: str, fact_id: str) -> None:
    conn.execute("DELETE FROM world_facts WHERE kind = ? AND id = ?", (kind, fact_id))
    conn.commit()
