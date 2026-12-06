"""用户层配置存储 — SQLite 单文件（账号/方案/补丁/路线）。

存放位置 %LOCALAPPDATA%\\GameBot\\db\\user_config.db，与安装目录物理隔离：
升级替换程序文件不会触碰用户数据。
"""

from ..route_names import (
    RouteNameConflictError,
    load_system_route_index,
    validate_user_route_name_conflicts,
)
from .backup import export_data, export_to_file, import_data, import_from_file, load_backup_file
from .db import MigrationError, connect, db_path, init_schema, legacy_db_path, migrate_if_needed
from .repo import (
    copy_profile,
    create_account,
    create_profile,
    create_route,
    delete_account,
    delete_override,
    delete_override_by_id,
    delete_profile,
    delete_route,
    get_account,
    get_profile,
    get_route,
    list_accounts,
    list_orphaned_overrides,
    list_overrides_for,
    list_profiles,
    list_routes,
    mark_orphaned,
    update_account,
    update_profile,
    update_profile_hero,
    update_route,
    upsert_override,
)

__all__ = [
    "connect",
    "db_path",
    "legacy_db_path",
    "init_schema",
    "migrate_if_needed",
    "MigrationError",
    "RouteNameConflictError",
    "load_system_route_index",
    "validate_user_route_name_conflicts",
    "export_data",
    "export_to_file",
    "import_data",
    "import_from_file",
    "load_backup_file",
    "create_account",
    "create_profile",
    "create_route",
    "copy_profile",
    "delete_account",
    "delete_override",
    "delete_override_by_id",
    "delete_profile",
    "delete_route",
    "get_account",
    "get_profile",
    "get_route",
    "list_accounts",
    "list_orphaned_overrides",
    "list_overrides_for",
    "list_profiles",
    "list_routes",
    "mark_orphaned",
    "update_account",
    "update_profile",
    "update_route",
    "upsert_override",
    "update_profile_hero",
]
