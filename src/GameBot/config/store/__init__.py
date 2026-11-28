"""用户层配置存储 — SQLite 单文件（账号/方案/补丁）。

存放位置 %LOCALAPPDATA%\\GameBot\\user_config.db，与安装目录物理隔离：
升级替换程序文件不会触碰用户数据。
"""

from .db import connect, db_path, init_schema
from .repo import (
    create_account,
    create_profile,
    delete_account,
    delete_override,
    delete_override_by_id,
    delete_profile,
    copy_profile,
    list_accounts,
    list_orphaned_overrides,
    list_overrides_for,
    list_profiles,
    upsert_override,
    update_profile_hero,
)

__all__ = [
    "connect",
    "db_path",
    "init_schema",
    "create_account",
    "create_profile",
    "copy_profile",
    "delete_account",
    "delete_override",
    "delete_override_by_id",
    "delete_profile",
    "list_accounts",
    "list_orphaned_overrides",
    "list_overrides_for",
    "list_profiles",
    "upsert_override",
    "update_profile_hero",
]
