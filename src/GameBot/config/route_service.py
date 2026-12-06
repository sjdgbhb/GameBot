"""路线实体业务服务 — 系统/用户路线读取、引用反查、fork。

供 config_ui API 使用；不接触窗口/输入/截图，仅在主环境运行。
"""

import copy
import sys
from pathlib import Path
from typing import Optional

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from .route_names import SystemRoute, load_system_route_index
from .store.repo import get_route
from .system.core import Config
from .system.derive import get_task_view


def _read_toml(path: Path) -> dict:
    with open(path, "rb") as f:
        return tomllib.load(f)


def system_route_content(route_id: str, config_dir: Optional[Path] = None) -> Optional[dict]:
    """读取系统路线类型化内容（执行=points；导航=from/to/路线级字段）。"""
    root = Path(config_dir) if config_dir is not None else Path(__file__).parent / "data"
    if "." not in route_id:
        path = root / "war3" / "jiubing2" / "routes" / f"{route_id}.toml"
        if not path.exists():
            return None
        node = _read_toml(path).get("this") or {}
        content = {"points": copy.deepcopy(node.get("points") or [])}
        if node.get("scene"):
            content["scene"] = node["scene"]
        if node.get("purpose"):
            content["purpose"] = node["purpose"]
        if node.get("return_anchor"):
            content["return_anchor"] = node["return_anchor"]
        return content

    sid, rid = route_id.split(".", 1)
    path = root / "war3" / "jiubing2" / "scenes" / f"{sid}.toml"
    if not path.exists():
        return None
    node = (((_read_toml(path).get("this") or {}).get("edges") or {}).get("routes") or {}).get(rid)
    return copy.deepcopy(node) if isinstance(node, dict) else None


def list_system_routes(config_dir: Optional[Path] = None) -> list[dict]:
    """系统路线管理视图列表（含内容，引用计数由 API 层补充）。"""
    index = load_system_route_index(config_dir)
    return [
        {
            "id": r.id,
            "name": r.name,
            "type": r.type,
            "readonly": True,
            "source": str(r.source),
            "content": system_route_content(r.id, config_dir),
        }
        for r in sorted(index.values(), key=lambda x: (x.type, x.id))
    ]


def get_any_route(conn, route_id: str, config_dir: Optional[Path] = None) -> tuple[Optional[dict], Optional[str]]:
    """按统一命名空间查路线，返回 (路线行, 'system'|'user'|None)。"""
    index = load_system_route_index(config_dir)
    sys_route: Optional[SystemRoute] = index.get(route_id)
    if sys_route is not None:
        return (
            {
                "id": sys_route.id,
                "name": sys_route.name,
                "type": sys_route.type,
                "readonly": True,
                "source": str(sys_route.source),
                "content": system_route_content(route_id, config_dir),
            },
            "system",
        )
    row = get_route(conn, route_id)
    if row is not None:
        row["readonly"] = False
        return row, "user"
    return None, None


def _raw_task_route(path: Path) -> Optional[str]:
    try:
        node = _read_toml(path).get("this") or {}
    except Exception:
        return None
    rid = node.get("route")
    return rid if isinstance(rid, str) else None


_SYSTEM_REFS_CACHE: dict[str, dict[str, str]] = {}


def scan_system_task_route_refs(cfg: Config, tasks_dir: Path) -> dict[str, str]:
    """扫描系统任务，返回 任务键(组.任务) -> 继承合并后的有效 route id。

    优先走 Config/get_task_view 以覆盖 extends 继承语义；单任务加载失败时
    退化读取文件自身 [this].route，保证反查 API 不因一个坏任务整体不可用。
    系统配置在进程内 immutable，按 tasks_dir 缓存避免每次反查重复全量加载。
    """
    cache_key = str(tasks_dir)
    if cache_key in _SYSTEM_REFS_CACHE:
        return dict(_SYSTEM_REFS_CACHE[cache_key])
    refs: dict[str, str] = {}
    if not tasks_dir.is_dir():
        return refs
    for group in sorted(tasks_dir.iterdir()):
        if not group.is_dir():
            continue
        for path in sorted(group.glob("*.toml")):
            key = f"{group.name}.{path.stem}"
            task_name = f"war3.jiubing2.tasks.{key}"
            rid = None
            try:
                merged = cfg.load_task(task_name)
                value = get_task_view(merged, task_name).get("route")
                rid = value if isinstance(value, str) else None
            except Exception:
                rid = _raw_task_route(path)
            if rid:
                refs[key] = rid
    _SYSTEM_REFS_CACHE[cache_key] = dict(refs)
    return refs


def collect_route_references(conn, cfg: Config, tasks_dir: Path, route_id: str) -> list[dict]:
    """收集路线全部引用方：系统任务有效引用 + global/task/account/profile 补丁。"""
    refs: list[dict] = []
    for task_key, rid in scan_system_task_route_refs(cfg, tasks_dir).items():
        if rid == route_id:
            refs.append({"kind": "system_task", "task": task_key, "label": f"系统任务 {task_key}"})

    rows = conn.execute(
        """SELECT id, scope, path, value, status FROM overrides
           WHERE path LIKE '%.route' ORDER BY id"""
    ).fetchall()
    profiles = {p["id"]: p for p in conn.execute("SELECT id, name, task, account FROM profiles").fetchall()}
    for row in rows:
        try:
            import json

            value = json.loads(row["value"])
        except Exception:
            value = row["value"]
        if value != route_id:
            continue
        scope = row["scope"]
        ref = {
            "kind": "override",
            "override_id": row["id"],
            "scope": scope,
            "path": row["path"],
            "status": row["status"],
            "label": f"补丁 {scope}",
        }
        if scope.startswith("profile:"):
            try:
                pid = int(scope.split(":", 1)[1])
            except ValueError:
                pid = None
            prof = profiles.get(pid)
            if prof:
                ref.update(
                    {
                        "profile_id": pid,
                        "profile": prof["name"],
                        "task": prof["task"],
                        "account": prof["account"],
                        "label": f"方案 {prof['name']}（{prof['task']}）",
                    }
                )
        elif scope.startswith("task:"):
            ref["task"] = scope.split(":", 1)[1]
            ref["label"] = f"任务级补丁 {ref['task']}"
        elif scope.startswith("account:"):
            ref["account"] = scope.split(":", 1)[1]
            ref["label"] = f"账号级补丁 {ref['account']}"
        elif scope == "global":
            ref["label"] = "全局补丁"
        refs.append(ref)
    return refs


def annotate_reference_counts(conn, cfg: Config, tasks_dir: Path, routes: list[dict]) -> list[dict]:
    """为路线列表补引用计数与引用方摘要。"""
    out = []
    for row in routes:
        refs = collect_route_references(conn, cfg, tasks_dir, row["id"])
        item = dict(row)
        item["reference_count"] = len(refs)
        item["references"] = refs
        out.append(item)
    return out
