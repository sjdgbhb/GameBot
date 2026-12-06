"""路线命名唯一性约束 — 系统路线索引与用户路线撞名检测。

系统路线有两类物理来源：
- 执行路线：`data/war3/jiubing2/routes/<id>.toml`，文件名即路线 id；
- 导航路线：`data/war3/jiubing2/scenes/<场景>.toml` 的
  `[this.edges.routes.<路线id>]`，全局 id 为 `<场景>.<路线id>`。

本模块只做命名空间索引与冲突检测，不消费路线内容。
"""

import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


class RouteNameConflictError(ValueError):
    """路线 id/显示名违反全局唯一约束。"""


@dataclass(frozen=True)
class SystemRoute:
    """系统路线命名索引项（仅冲突检测所需字段）。"""

    id: str
    name: str
    type: str
    source: Path


def default_config_dir() -> Path:
    """出厂配置目录（与源码包内 config/data 对应）。"""
    return Path(__file__).parent / "data"


def _load_toml(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def _add_system_route(index: dict[str, SystemRoute], route: SystemRoute) -> None:
    existing = index.get(route.id)
    if existing is not None:
        raise RouteNameConflictError(f"系统路线 id 重复: '{route.id}'（{existing.source} 与 {route.source}）")
    index[route.id] = route


def load_system_route_index(config_dir: Optional[Path] = None) -> dict[str, SystemRoute]:
    """扫描出厂层系统路线，返回 `路线 id -> 命名索引项`。

    导航路线当前多数没有显式 `name`；其显示名在管理模型落地前退化为全局 id。
    这不会影响唯一性判断——id 本身就参与全局命名空间。
    """
    root = Path(config_dir) if config_dir is not None else default_config_dir()
    index: dict[str, SystemRoute] = {}

    routes_dir = root / "war3" / "jiubing2" / "routes"
    if routes_dir.is_dir():
        for path in sorted(routes_dir.glob("*.toml")):
            raw = _load_toml(path)
            node = raw.get("this") or {}
            rid = path.stem
            _add_system_route(
                index,
                SystemRoute(
                    id=rid,
                    name=str(node.get("name") or rid),
                    type=str(node.get("type") or "execution"),
                    source=path,
                ),
            )

    scenes_dir = root / "war3" / "jiubing2" / "scenes"
    if scenes_dir.is_dir():
        for path in sorted(scenes_dir.glob("*.toml")):
            raw = _load_toml(path)
            scene_node = raw.get("this") or {}
            entries = (scene_node.get("edges") or {}).get("routes") or {}
            if not isinstance(entries, dict):
                continue
            sid = path.stem
            for rid, rcfg in entries.items():
                ref = f"{sid}.{rid}"
                name = rcfg.get("name") if isinstance(rcfg, dict) else None
                _add_system_route(
                    index,
                    SystemRoute(
                        id=ref,
                        name=str(name or ref),
                        type="navigation",
                        source=path,
                    ),
                )
    return index


def _system_conflict_messages(route_id: str, name: str, system_routes: dict[str, SystemRoute]) -> list[str]:
    messages = []
    by_id = system_routes.get(route_id)
    if by_id is not None:
        messages.append(f"路线 id '{route_id}' 已被系统路线占用（{by_id.source}）")
    for sys_route in system_routes.values():
        if sys_route.name == name:
            messages.append(f"路线显示名 '{name}' 已被系统路线 '{sys_route.id}' 占用（{sys_route.source}）")
            break
    return messages


def assert_no_system_route_conflict(
    route_id: str,
    name: str,
    system_routes: dict[str, SystemRoute],
) -> None:
    """创建/重命名用户路线前校验：不得抢占任一系统路线 id 或显示名。"""
    messages = _system_conflict_messages(route_id, name, system_routes)
    if messages:
        raise RouteNameConflictError("；".join(messages))


def assert_route_identity_available(
    conn: sqlite3.Connection,
    route_id: str,
    name: str,
    *,
    system_routes: Optional[dict[str, SystemRoute]] = None,
    exclude_id: Optional[str] = None,
) -> None:
    """校验待写入的用户路线 id/显示名可用。

    检查顺序：系统路线占用 → 其他用户路线占用。`exclude_id` 用于重命名时
    排除路线自身；SQLite 唯一约束仍作为最后防线保留。
    """
    index = load_system_route_index() if system_routes is None else system_routes
    assert_no_system_route_conflict(route_id, name, index)

    rows = conn.execute("SELECT id, name FROM routes").fetchall()
    for row in rows:
        if exclude_id is not None and row["id"] == exclude_id:
            continue
        if row["id"] == route_id:
            raise RouteNameConflictError(f"路线 id '{route_id}' 已被用户路线 '{row['name']}' 占用")
        if row["name"] == name:
            raise RouteNameConflictError(f"路线显示名 '{name}' 已被用户路线 '{row['id']}' 占用")


def validate_user_route_name_conflicts(
    conn: sqlite3.Connection,
    *,
    config_dir: Optional[Path] = None,
) -> None:
    """加载用户路线前校验存量数据与当前系统路线无命名冲突。

    主要用于程序升级场景：旧版本合法的用户路线，可能撞上新版本新增的系统
    路线。冲突必须显式报错，不能静默覆盖任一方数据。
    """
    rows = conn.execute("SELECT id, name FROM routes ORDER BY id").fetchall()
    if not rows:
        return
    system_routes = load_system_route_index(config_dir)
    messages: list[str] = []

    seen_ids: dict[str, str] = {}
    seen_names: dict[str, str] = {}
    for row in rows:
        rid, name = row["id"], row["name"]
        for message in _system_conflict_messages(rid, name, system_routes):
            messages.append(
                f"用户路线 '{rid}'（显示名 '{name}'）与程序新增/现有系统路线冲突：{message}；请先改名或删除该用户路线"
            )
        if rid in seen_ids:
            messages.append(f"用户路线 id '{rid}' 重复（'{seen_ids[rid]}' 与 '{name}'）")
        else:
            seen_ids[rid] = name
        if name in seen_names:
            messages.append(f"用户路线显示名 '{name}' 重复（'{seen_names[name]}' 与 '{rid}'）")
        else:
            seen_names[name] = rid

    if messages:
        detail = "\n".join(f"- {m}" for m in messages)
        raise RouteNameConflictError(f"用户路线命名冲突，加载中止：\n{detail}")
