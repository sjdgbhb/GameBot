"""SQLite 用户配置库 — 位置、连接、schema 初始化与版本迁移。

设计约束：
- 库存放 %LOCALAPPDATA%\\GameBot\\db\\user_config.db，绝不放安装目录——
  升级整体替换程序文件时用户数据物理隔离、天然无损；
- schema 用 PRAGMA user_version 版本化，启动时按需差量迁移；
- 迁移失败保护：迁移前自动备份原库文件，失败时恢复备份并提示备份位置，
  不得破坏原库；
- WAL 模式：配置器（唯一写入口）与任务进程（只读快照）并发安全。
"""

import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from importlib import metadata
from pathlib import Path
from typing import Callable, Dict, Optional

from GameBot.utils.process_lock import NamedMutex

from ..route_names import validate_user_route_name_conflicts
from .path_migrations import apply_path_migrations, has_pending_path_migrations

SCHEMA_VERSION = 6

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
    hero       TEXT DEFAULT '',           -- 英雄选择（空 = 跟随任务 YAML 继承链）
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


def _default_float_x() -> int:
    """浮窗默认 X：沿用运行时“屏幕右侧留 20px”的规则换算为绝对坐标。"""
    width = 1920
    try:
        import ctypes

        width = int(ctypes.windll.user32.GetSystemMetrics(0)) or width
    except Exception:
        pass
    return max(0, width - 300 - 20)


def _migrate_v4_float_x(conn: sqlite3.Connection) -> None:
    """v4：账号浮窗从仅 Y 坐标升级为屏幕绝对 XY 坐标。

    旧行为是 X 自动靠右、Y 存库。迁移时按当前主屏宽度把“自动靠右”
    固化为等效绝对 X，避免升级后浮窗位置漂移；用户随后可在配置器显式改 XY。
    """
    cols = {r[1] for r in conn.execute("PRAGMA table_info(accounts)").fetchall()}
    if "float_x" not in cols:
        conn.execute("ALTER TABLE accounts ADD COLUMN float_x INTEGER")
    conn.execute("UPDATE accounts SET float_x=? WHERE float_x IS NULL", (_default_float_x(),))


def _migrate_v6_inventory_slot_base(conn: sqlite3.Connection) -> None:
    """v6：物品栏格子编号从 0-based（0~5）改为 1-based（1~6），与游戏内快捷键一致。

    重写 overrides 中携带格子编号的补丁值：
    - hero.inventory：list[{slot, ...}]，各项 slot +1
    - hero.inventory_slots / kk.hotkeys.inventory_slots：list[{slot, hotkey}]，slot +1；
      旧版 dict 形式 {"<slot>": <hotkey>} 的十进制数字键同样 +1
    迁移按版本门槛只执行一次且在事务内完成（失败整体回滚），不依赖脚本幂等。
    """
    paths = ("hero.inventory", "hero.inventory_slots", "kk.hotkeys.inventory_slots")
    rows = conn.execute(
        f"SELECT id, path, value FROM overrides WHERE path IN ({','.join('?' * len(paths))})",
        paths,
    ).fetchall()
    for row in rows:
        try:
            value = json.loads(row["value"])
        except (json.JSONDecodeError, TypeError):
            continue
        changed = False
        if isinstance(value, list):
            for entry in value:
                if isinstance(entry, dict) and isinstance(entry.get("slot"), int) and 0 <= entry["slot"] <= 5:
                    entry["slot"] += 1
                    changed = True
        elif isinstance(value, dict):
            bumped = {}
            for k, v in value.items():
                if isinstance(k, str) and k.isdigit() and 0 <= int(k) <= 5:
                    bumped[str(int(k) + 1)] = v
                    changed = True
                else:
                    bumped[k] = v
            if changed:
                value = bumped
        if changed:
            conn.execute(
                "UPDATE overrides SET value=? WHERE id=?",
                (json.dumps(value, ensure_ascii=False), row["id"]),
            )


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
    # v4：账号浮窗 X 坐标（迁移时把旧的“自动靠右”固化为等效绝对坐标）
    4: _migrate_v4_float_x,
    # v5：用户层世界事实表。锚点/移动事实与 dot-path 补丁分离；payload 为 JSON，
    # 配置加载时按场景闭包注入，用户层可 fork/覆盖系统事实而不改出厂 YAML。
    5: """
CREATE TABLE IF NOT EXISTS world_facts (
    kind       TEXT NOT NULL CHECK(kind IN ('anchor', 'movement_fact')),
    id         TEXT NOT NULL,          -- 全定位 id：anchor 为 <场景>.<锚点>，movement_fact 为 <场景>.<事实>
    namespace  TEXT NOT NULL,          -- 所属场景 id
    payload    TEXT NOT NULL,          -- JSON 序列化事实内容
    source     TEXT NOT NULL DEFAULT 'user',
    forked_from TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT DEFAULT (datetime('now', 'localtime')),
    PRIMARY KEY(kind, id)
);

CREATE INDEX IF NOT EXISTS idx_world_facts_namespace ON world_facts(namespace);
""",
    # v6：物品栏格子编号 0-based → 1-based（与游戏内快捷键一致），重写补丁值
    6: _migrate_v6_inventory_slot_base,
}


class MigrationError(RuntimeError):
    """迁移失败——原库已恢复备份，消息中携带备份文件位置。"""


def _user_data_root() -> Path:
    """GameBot 本机用户数据根目录。"""
    base = os.environ.get("LOCALAPPDATA")
    if base:
        root = Path(base)
    else:  # 非典型环境兜底：用户主目录
        root = Path.home() / "AppData" / "Local"
    return root / "GameBot"


def db_path() -> Path:
    """用户配置库路径（%LOCALAPPDATA%\\GameBot\\db\\user_config.db）。"""
    return _user_data_root() / "db" / "user_config.db"


def legacy_db_path() -> Path:
    """旧版用户配置库路径（%LOCALAPPDATA%\\GameBot\\user_config.db）。"""
    return _user_data_root() / "user_config.db"


def _relocate_legacy_db_if_needed(target: Path) -> None:
    """把旧版根目录用户库迁移到 db 子目录；原库数据优先完整复制后再清理。

    复制走 SQLite backup API，而不是裸拷贝文件：WAL 中已提交数据也会进入新库，
    且副本是事务一致快照。只有新库落盘成功后才清理旧库及 WAL/SHM 侧车文件；
    失败时抛错并保留旧库原位，避免升级把用户数据弄丢。旧迁移备份文件也一并
    移入 db 目录，保持用户数据不直接散落在 GameBot 根目录。
    """
    legacy = legacy_db_path()
    if target.exists() or not legacy.exists() or legacy == target:
        return

    # 多开任务进程可能升级后同时启动；机器级互斥锁保证只有一个进程执行搬迁，
    # 其他进程等待后重检查目标文件，避免并发 backup/replace/删除相互踩踏。
    mutex = NamedMutex(r"Local\GameBot_UserConfig_Relocate")
    if not mutex.acquire(timeout_ms=10000):
        raise MigrationError("用户配置库迁移到 db 目录时获取互斥锁超时；请关闭其他 GameBot 进程后重试。")
    try:
        if target.exists() or not legacy.exists():
            return

        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.relocating")
        try:
            if tmp.exists():
                tmp.unlink()
            source = sqlite3.connect(str(legacy))
            try:
                dest = sqlite3.connect(str(tmp))
                try:
                    source.backup(dest)
                finally:
                    dest.close()
            finally:
                source.close()
            os.replace(tmp, target)
        except Exception as e:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise MigrationError(f"用户配置库迁移到 db 目录失败：{e}。原库仍位于 {legacy}，未被修改。") from e

        # 新库已经成功落盘后，旧库侧车文件只是冗余副本。清理失败（例如旧库仍被
        # 运行中的任务进程占用）不阻塞启动——新目录中的库已经是权威副本。
        for suffix in ("", "-wal", "-shm", "-journal"):
            try:
                Path(str(legacy) + suffix).unlink()
            except (FileNotFoundError, OSError):
                pass
        for backup in legacy.parent.glob(f"{legacy.name}.bak-*"):
            try:
                if backup.is_file():
                    shutil.move(str(backup), str(target.parent / backup.name))
            except OSError:
                pass
    finally:
        mutex.release()


def current_app_version() -> str:
    """当前应用版本。

    版本单一事实来源是 pyproject.toml 的 project.version：源码/ editable 安装经
    importlib.metadata 读取；冻结包读取打包时由 pyproject 生成的 build_info.json。
    找不到时返回 0.0.0（不触发路径迁移，避免因版本不明误写用户补丁）。
    """
    try:
        return metadata.version("GameBot")
    except metadata.PackageNotFoundError:
        pass

    candidates = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.extend([exe_dir / "build_info.json", exe_dir.parent / "build_info.json"])
    for path in candidates:
        try:
            if path.exists():
                version = json.loads(path.read_text(encoding="utf-8")).get("version")
                if version:
                    return str(version)
        except Exception:
            pass
    return "0.0.0"


def connect(
    path: Path | None = None,
    *,
    config_dir: Path | None = None,
    validate_routes: bool = True,
    app_version: str | None = None,
    migrations_file: Path | None = None,
    migrate_paths: bool = True,
) -> sqlite3.Connection:
    """打开（必要时创建）数据库连接并确保 schema 就绪。

    任务进程只读快照场景也用本函数——SQLite WAL 下读写并发安全，
    写入口唯一性靠架构约束（只有配置器写）而非连接属性保证。

    打开时同步校验存量用户路线与当前出厂系统路线的命名唯一性；
    程序升级新增系统路线撞上既有用户路线时，在此处显式报错而不是静默覆盖。
    默认路径首次打开时会把旧版根目录 user_config.db 自动搬迁到 db 子目录
    （机器级互斥锁防多开并发踩踏，旧库数据先完整复制再清理）。

    :param config_dir: 出厂配置目录（测试可注入临时目录）；缺省为包内 config/data
    :param validate_routes: 测试/迁移工具可关闭路线命名加载校验
    :param app_version: 当前应用版本（测试注入）；缺省从包元数据/build_info 解析
    :param migrations_file: 路径迁移表（测试注入）；缺省为出厂 path_migrations.json
    :param migrate_paths: 是否应用补丁路径迁移；任务进程传 False 保持只读快照边界，
        配置器/维护工具使用默认 True（配置器是用户库唯一写入口）
    """
    p = path or db_path()
    if p == db_path():
        _relocate_legacy_db_if_needed(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        init_schema(conn)
        migrate_if_needed(conn, p)
        version = app_version or current_app_version()
        if migrate_paths:
            if has_pending_path_migrations(conn, version, migrations_file):
                schema_version = conn.execute("PRAGMA user_version").fetchone()[0]
                backup = _backup_db(p, schema_version, label="-path")
                try:
                    apply_path_migrations(conn, version, migrations_file)
                except Exception as e:
                    conn.rollback()
                    _restore_backup(conn, p, backup)
                    raise MigrationError(
                        f"用户补丁路径迁移失败（app v{version}）：{e}。"
                        f"原库已恢复，备份文件位于 {backup}——如数据异常请用备份文件人工核对恢复。"
                    ) from e
            else:
                # 无路径迁移条目时也推进 app_version，避免每次打开重复扫描迁移表。
                apply_path_migrations(conn, version, migrations_file)
        if validate_routes:
            validate_user_route_name_conflicts(conn, config_dir=config_dir)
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


def _backup_db(db_file: Path, version: int, label: str = "") -> Path:
    """迁移前备份原库文件（含 WAL 内容先落盘）。"""
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    backup = db_file.with_name(f"{db_file.name}.bak-v{version}{label}-{stamp}")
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
