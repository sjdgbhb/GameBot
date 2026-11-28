"""SQLite 用户配置库 — 位置、连接、schema 初始化与版本迁移。

设计约束：
- 库存放 %LOCALAPPDATA%\\GameBot\\user_config.db，绝不放安装目录——
  升级整体替换程序文件时用户数据物理隔离、天然无损；
- schema 用 PRAGMA user_version 版本化，启动时按需差量迁移；
- WAL 模式：配置器（唯一写入口）与任务进程（只读快照）并发安全。
"""

import os
import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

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
    init_schema(conn)
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """按 PRAGMA user_version 初始化/迁移 schema。"""
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version < 1:
        conn.executescript(_SCHEMA_V1)
        conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        conn.commit()
