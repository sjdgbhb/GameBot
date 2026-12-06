"""配置路径迁移表应用器 — 版本升级后补丁路径的自动改写。

机制（spec config-store / config-resolution）：
- `path_migrations.json` 随版本发布，记录各版本的重命名/删除条目：
  `{"migrations": [{"version": "0.2.0", "paths": {"旧路径": "新路径", "被删路径": null}}]}`
- DB meta 表记录上次应用的 app_version，启动时按版本差量应用；
- 改写按前缀匹配：补丁路径等于旧路径或以其为前缀（子路径）都改写，保留后缀；
- 值为 null 表示该配置路径在新版本被删除——补丁标记 orphaned（永不静默删除），
  留待用户在失效补丁界面处理；
- 改写目标路径与同 scope 既有补丁冲突时，被改写补丁标记 orphaned 而非覆盖——
  用户数据永不静默丢失。
"""

import json
import re
import sqlite3
from pathlib import Path
from typing import Optional, Tuple

from .repo import mark_orphaned

# 默认迁移表位置：随程序版本发布（出厂层，与 YAML 配置同目录）
DEFAULT_MIGRATIONS_FILE = Path(__file__).parent.parent / "data" / "path_migrations.json"


def parse_version(v: str) -> Tuple[int, ...]:
    """'0.2.0' → (0, 2, 0)；非数字段按 0 处理。"""
    parts = []
    for seg in str(v).split("."):
        try:
            parts.append(int(seg))
        except ValueError:
            parts.append(0)
    return tuple(parts) or (0,)


def _version_gt(a: str, b: str) -> bool:
    """a > b（长度不齐补零比较）。"""
    ta, tb = parse_version(a), parse_version(b)
    n = max(len(ta), len(tb))
    ta += (0,) * (n - len(ta))
    tb += (0,) * (n - len(tb))
    return ta > tb


def get_meta(conn: sqlite3.Connection, key: str) -> Optional[str]:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()


def load_path_migrations(path: Optional[Path] = None) -> list:
    """读取迁移表文件，返回按版本排序的条目列表。文件不存在/为空则无条目。"""
    p = path or DEFAULT_MIGRATIONS_FILE
    if not Path(p).exists():
        return []
    data = json.loads(Path(p).read_text(encoding="utf-8"))
    entries = data.get("migrations", []) if isinstance(data, dict) else []
    return sorted(entries, key=lambda e: parse_version(e.get("version", "0")))


def has_pending_path_migrations(
    conn: sqlite3.Connection,
    app_version: str,
    migrations_file: Optional[Path] = None,
) -> bool:
    """判断 (stored, app_version] 区间是否存在待应用的路径迁移条目。"""
    stored = get_meta(conn, "app_version") or "0.0.0"
    if not _version_gt(app_version, stored):
        return False
    return any(
        _version_gt(entry.get("version", "0"), stored) and not _version_gt(entry.get("version", "0"), app_version)
        for entry in load_path_migrations(migrations_file)
    )


def apply_path_migrations(
    conn: sqlite3.Connection,
    app_version: str,
    migrations_file: Optional[Path] = None,
) -> dict:
    """按 app_version 差量应用路径迁移表，返回处理报告。

    报告：{"applied_versions": [...], "rewritten": n, "orphaned": n, "conflicts": [...]}
    """
    report = {"applied_versions": [], "rewritten": 0, "orphaned": 0, "conflicts": []}
    stored = get_meta(conn, "app_version") or "0.0.0"
    if not _version_gt(app_version, stored):
        return report  # 无新版本，无需迁移

    for entry in load_path_migrations(migrations_file):
        ver = entry.get("version", "0")
        if not (_version_gt(ver, stored) and not _version_gt(ver, app_version)):
            continue  # 只应用 (stored, app_version] 区间的条目
        # 最长旧路径优先：整表迁移不能抢先把已单独声明的特殊子路径改写掉
        # （如 blackstone.loop_interval_time 必须先于 blackstone 整表迁移）。
        paths = sorted((entry.get("paths") or {}).items(), key=lambda item: len(item[0]), reverse=True)
        for old_path, new_path in paths:
            _apply_one(conn, old_path, new_path, report)
        report["applied_versions"].append(ver)

    set_meta(conn, "app_version", app_version)
    return report


def _wildcard_match(pattern: str, path: str):
    """匹配带 * 的旧路径，返回 (通配捕获, 后缀)；不匹配返回 None。

    `*` 只匹配单个路径段内部字符（不跨越 `.`），既可为空——因此
    `personal*.task_times` 同时覆盖基任务 `personal` 与变体 `personal_玩家`。
    与无通配规则一致，命中路径本身或其点分后缀都视为匹配。
    """
    star_count = pattern.count("*")
    regex = re.escape(pattern).replace(r"\*", "([^.]*)")
    match = re.match(rf"^{regex}(?:\..+)?$", path)
    if match is None:
        return None
    groups = match.groups()
    # 末尾一个捕获是可选后缀；但正则是非捕获写法时 groups 只有通配捕获，
    # 因此单独再算后缀，避免依赖正则分组数量。
    prefix_match = re.match(rf"^{regex}", path)
    suffix = path[prefix_match.end() :] if prefix_match is not None else ""
    if suffix and not suffix.startswith("."):
        return None
    return groups[:star_count], suffix


def _backfill_wildcards(pattern: str, captures) -> str:
    """按捕获顺序回填新路径中的 *。"""
    result = pattern
    for capture in captures:
        result = result.replace("*", capture, 1)
    return result


def _apply_one(conn: sqlite3.Connection, old_path: str, new_path, report: dict) -> None:
    """应用单条路径迁移（前缀匹配改写 / null 标记失效，支持段内 * 通配）。"""
    if "*" in old_path:
        all_rows = conn.execute("SELECT id, scope, path FROM overrides").fetchall()
        rows = []
        for row in all_rows:
            matched = _wildcard_match(old_path, row["path"])
            if matched is not None:
                rows.append((row, matched))
    else:
        exact_rows = conn.execute(
            "SELECT id, scope, path FROM overrides WHERE path = ? OR path LIKE ?",
            (old_path, old_path + ".%"),
        ).fetchall()
        rows = [(row, ((), row["path"][len(old_path) :])) for row in exact_rows]

    for row, (captures, suffix) in rows:
        if new_path is None:
            # 配置路径被新版本删除——标记失效，绝不删除记录
            mark_orphaned(conn, row["id"], True)
            report["orphaned"] += 1
            continue
        target = _backfill_wildcards(new_path, captures) + suffix
        clash = conn.execute(
            "SELECT id FROM overrides WHERE scope = ? AND path = ? AND id != ?",
            (row["scope"], target, row["id"]),
        ).fetchone()
        if clash is not None:
            # 目标路径已有同 scope 补丁——被改写补丁标记失效而非覆盖，用户人工处理
            mark_orphaned(conn, row["id"], True)
            report["conflicts"].append({"scope": row["scope"], "old": row["path"], "target": target})
            report["orphaned"] += 1
            continue
        conn.execute("UPDATE overrides SET path = ? WHERE id = ?", (target, row["id"]))
        report["rewritten"] += 1
    conn.commit()
