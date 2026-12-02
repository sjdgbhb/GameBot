"""用户层配置存储 — SQLite 单文件（账号/方案/补丁）。

存放位置 %LOCALAPPDATA%\\GameBot\\user_config.db，与安装目录物理隔离：
升级替换程序文件不会触碰用户数据。
"""

from .backup import export_data, export_to_file, import_data, import_from_file, load_backup_file
from .db import MigrationError, connect, db_path, init_schema, migrate_if_needed
from .repo import (
    create_account,
    create_profile,
    delete_account,
    delete_override,
    delete_override_by_id,
    delete_profile,
    copy_profile,
    get_account,
    get_profile,
    list_accounts,
    list_orphaned_overrides,
    list_overrides_for,
    list_profiles,
    mark_orphaned,
    update_account,
    update_profile,
    upsert_override,
    update_profile_hero,
)

__all__ = [
    "connect",
    "db_path",
    "init_schema",
    "migrate_if_needed",
    "MigrationError",
    "export_data",
    "export_to_file",
    "import_data",
    "import_from_file",
    "load_backup_file",
    "create_account",
    "create_profile",
    "copy_profile",
    "delete_account",
    "delete_override",
    "delete_override_by_id",
    "delete_profile",
    "get_account",
    "get_profile",
    "list_accounts",
    "list_orphaned_overrides",
    "list_overrides_for",
    "list_profiles",
    "mark_orphaned",
    "update_account",
    "update_profile",
    "upsert_override",
    "update_profile_hero",
]
