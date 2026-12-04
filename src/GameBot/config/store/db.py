"""SQLite 用户配置库 — 位置、连接、schema 初始化与版本迁移。

设计约束：
- 库存放 %LOCALAPPDATA%\\GameBot\\user_config.db，绝不放安装目录——
  升级整体替换程序文件时用户数据物理隔离、天然无损；
- schema 用 PRAGMA user_version 版本化，启动时按需差量迁移；
- 迁移失败保护：迁移前自动备份原库文件，失败时恢复备份并提示备份位置，
  不得破坏原库；
- WAL 模式：配置器（唯一写入口）与任务进程（只读快照）并发安全。
"""

import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Optional

SCHEMA_VERSION = 3

_SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS accounts (
    nickname  TEXT PRIMARY KEY,      -- KK 平台昵称，即 target_player
    float_y   INTEGER DEFAULT 100,   -- 浮窗 y 偏移（多开错开浮窗）
    note      TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS profiles (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,             -- 用户命名，如"刷装备任务1"
    task       TEXT NOT NULL,             -- 基础任务标识（组.任务，如 endless.endless）
    account    TEXT NOT NULL REFERENCES accounts(nickname) ON DELETE CASCADE,
    hero       TEXT DEFAULT '',           -- 英雄选择（空 = 跟随任务 TOML 继承链）
    enabled    INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS overrides (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    scope      TEXT NOT NULL,   -- 'global' | 'task:<task>' | 'account:<nick>' | 'profile:<id>'
    path       TEXT NOT NULL,   -- 配置树 dot-path，如 war3.jiubing2.task_query
    value      TEXT NOT NULL,   -- JSON 序列化的叶子值或子树
    status     TEXT NOT NULL DEFAULT 'active',   -- active | orphaned（失效但保留）
    updated_at TEXT DEFAULT (datetime('now', 'localtime')),
    UNIQUE(scope, path)
);

CREATE INDEX IF NOT EXISTS idx_overrides_scope ON overrides(scope);
"""

# 迁移脚本表：目标版本号 → 迁移函数(conn) 或 SQL 脚本字符串。
# 启动时按 user_version 差量顺序执行。迁移脚本须幂等（崩溃重入安全）。
_MIGRATIONS: Dict[int, "str | Callable[[sqlite3.Connection], None]"] = {
    # v2：meta 键值表——记录 app_version（path 迁移表差量应用的基准）等库级元数据
    2: """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
""",
    # v3：用户路线实体表。路线内容是 JSON 序列化 blob，实体本身独立于
    # dot-path 补丁；fork 后完全独立，不记录来源模板。
    3: """
CREATE TABLE IF NOT EXISTS routes (
    id         TEXT PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,   -- 显示名，用户路线间全局唯一
    type       TEXT NOT NULL CHECK(type IN ('execution', 'navigation')),
    content    TEXT NOT NULL,          -- JSON 序列化路线内容
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_routes_type ON routes(type);
""",
}


class MigrationError(RuntimeError):
    """迁移失败——原库已恢复备份，消息中携带备份文件位置。"""


def db_path() -> Path:
    """用户配置库路径（%LOCALAPPDATA%\\GameBot\\user_config.db）。"""
    base = os.environ.get("LOCALAPPDATA")
    if base:
        root = Path(base)
    else:  # 非典型环境兜底：用户主目录
        root = Path.home() / "AppData" / "Local"
    return root / "GameBot" / "user_config.db"


def connect(path: Path | None = None) -> sqlite3.Connection:
    """打开（必要时创建）数据库连接并确保 schema 就绪。

    任务进程只读快照场景也用本函数——SQLite WAL 下读写并发安全，
    写入口唯一性靠架构约束（只有配置器写）而非连接属性保证。
    """
    p = path or db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        init_schema(conn)
        migrate_if_needed(conn, p)
    except Exception:
        conn.close()
        raise
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """全新库的 schema 初始化（v1 全量建表）。

    版本号固定写 1——后续版本的差量迁移由 migrate_if_needed 按序执行，
    保证全新库与升级库走同一条迁移路径（迁移逻辑只有一个真相）。
    """
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version < 1:
        conn.executescript(_SCHEMA_V1)
        conn.execute("PRAGMA user_version=1")
        conn.commit()


def migrate_if_needed(
    conn: sqlite3.Connection,
    db_file: Path,
    migrations: Optional[Dict[int, "str | Callable"]] = None,
    target_version: Optional[int] = None,
) -> bool:
    """按 user_version 差量顺序执行迁移，返回是否有迁移发生。

    失败保护：迁移前把原库文件复制为 `<db>.bak-v<版本>-<时间戳>`；
    任一迁移失败即回滚并恢复备份文件，抛 MigrationError（消息含备份位置）。
    备份文件保留不删——恢复后的原库即备份内容，用户可凭备份人工核对。

    :param migrations: 可注入的迁移表（默认用全局 _MIGRATIONS，测试注入模拟迁移）
    :param target_version: 目标版本（默认 SCHEMA_VERSION）
    """
    migrations = _MIGRATIONS if migrations is None else migrations
    target = SCHEMA_VERSION if target_version is None else target_version
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version >= target:
        return False

    pending = sorted(v for v in migrations if version < v <= target)
    if not pending:
        # 无迁移脚本路径（如版本配置异常）——原地踏步，不阻塞启动
        return False

    backup = _backup_db(db_file, version)
    try:
        for v in pending:
            script = migrations[v]
            if callable(script):
                script(conn)
            else:
                conn.executescript(script)
            conn.execute(f"PRAGMA user_version={v}")
            conn.commit()
    except Exception as e:
        conn.rollback()
        _restore_backup(conn, db_file, backup)
        raise MigrationError(
            f"用户配置库迁移失败（v{version} → v{target}）：{e}。"
            f"原库已恢复，备份文件位于 {backup}——如数据异常请用备份文件人工核对恢复。"
        ) from e
    return True


def _backup_db(db_file: Path, version: int) -> Path:
    """迁移前备份原库文件（含 WAL 内容先落盘）。"""
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    backup = db_file.with_name(f"{db_file.name}.bak-v{version}-{stamp}")
    if db_file.exists():
        # WAL 模式下先 checkpoint 确保主库文件完整
        try:
            src = sqlite3.connect(str(db_file))
            src.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            src.close()
        except sqlite3.Error:
            pass  # checkpoint 失败不阻塞备份——复制主文件仍优于无备份
        shutil.copy2(db_file, backup)
    return backup


def _restore_backup(conn: sqlite3.Connection, db_file: Path, backup: Path) -> None:
    """迁移失败后恢复备份。连接已打开时先关闭句柄再复制（Windows 文件锁）。"""
    if not backup.exists():
        return
    try:
        conn.close()
    except sqlite3.Error:
        pass
    shutil.copy2(backup, db_file)
