"""配置器服务 — 方案管理 + 合并配置树 + 补丁编辑 + schema + 启动集成 API。

启动：uv run python -m GameBot.config_ui.server（默认 127.0.0.1:18099）

前端为 Vue3（frontend/，构建产物 dist/ 由本服务托管）。
已否决的 vanilla 继承树原型已废弃删除，不得回退。
"""

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from GameBot.config.profiles import load_task_with_profile, task_key_of
from GameBot.config.store import (
    connect,
    create_account,
    create_profile,
    copy_profile,
    delete_account,
    delete_override,
    delete_override_by_id,
    delete_profile,
    list_accounts,
    list_orphaned_overrides,
    list_overrides_for,
    list_profiles,
    update_account,
    update_profile_hero,
    upsert_override,
)
from GameBot.config.store.repo import get_profile
from GameBot.config.system.core import config as cfg_singleton
from GameBot.config.schema_gen import generate_schema
from GameBot.config_ui.snapshot import build_snapshot, _find_hero_key
from GameBot.config import get_task_view
from GameBot.config.store.backup import export_data, import_data
from GameBot.config_ui.launcher import process_manager
from GameBot.utils.file_io import load_toml

TASKS_DIR = Path(__file__).parent.parent / "config" / "data" / "war3" / "jiubing2" / "tasks"
HEROES_DIR = Path(__file__).parent.parent / "config" / "data" / "war3" / "jiubing2" / "heroes"

# 危险字段清单走 TOML 配置而非硬编码（4.3）
_UI_CONFIG = (load_toml(Path(__file__).parent / "config_ui.toml") or {}).get("this", {})
DANGEROUS_FIELDS: list = _UI_CONFIG.get("dangerous_fields", [])


def is_dangerous(path: str) -> bool:
    """叶子路径命中危险清单（精确或前缀）。"""
    for d in DANGEROUS_FIELDS:
        if path == d or (d.endswith(".") and path.startswith(d)):
            return True
    return False


# ------------------------------ 请求模型 ------------------------------

class AccountIn(BaseModel):
    nickname: str
    float_y: int = 100
    note: str = ""


class ProfileIn(BaseModel):
    name: str
    task: str
    account: str
    hero: str = ""


class CopyIn(BaseModel):
    name: str


class HeroIn(BaseModel):
    hero: str = ""


class OverrideIn(BaseModel):
    scope: str
    path: str
    value: object


class OverrideDel(BaseModel):
    scope: str
    path: str


# ------------------------------ 辅助 ------------------------------

def scan_tasks() -> list[dict]:
    """扫描任务 TOML：id 为 组.文件名（如 endless.endless），label 取文件名。"""
    tasks = []
    if not TASKS_DIR.exists():
        return tasks
    for group in sorted(TASKS_DIR.iterdir()):
        if not group.is_dir():
            continue
        for f in sorted(group.glob("*.toml")):
            tasks.append({"id": f"{group.name}.{f.stem}", "label": f"{group.name}/{f.stem}"})
    return tasks


def scan_heroes() -> list[str]:
    if not HEROES_DIR.exists():
        return []
    return sorted(f.stem for f in HEROES_DIR.glob("*.toml"))


def full_task_name(task_key: str) -> str:
    """endless.endless → war3.jiubing2.tasks.endless.endless"""
    return f"war3.jiubing2.tasks.{task_key}"


def strip_meta(node):
    """递归剔除 _ 开头的控制键（_extends 等），供前端展示。"""
    if isinstance(node, dict):
        return {k: strip_meta(v) for k, v in node.items() if not k.startswith("_")}
    if isinstance(node, list):
        return [strip_meta(v) for v in node]
    return node


# ------------------------------ 应用 ------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 启动时建库/迁移；运行期每请求新建连接——FastAPI sync 端点跑在线程池，
    # sqlite 连接不能跨线程共享，且 connect 开销极小
    conn = connect()
    conn.close()
    yield


app = FastAPI(title="GameBot 配置器原型", lifespan=lifespan)


def db() -> sqlite3.Connection:
    """每请求独立连接（线程安全）；调用方负责关闭。"""
    return connect()


# ------------------------------ 任务/英雄 ------------------------------

@app.get("/api/tasks")
def api_tasks():
    return {"tasks": scan_tasks()}


# ------------------------------ 账号 ------------------------------

@app.get("/api/accounts")
def api_list_accounts():
    return list_accounts(db())


@app.post("/api/accounts")
def api_create_account(body: AccountIn):
    try:
        create_account(db(), body.nickname, body.float_y, body.note)
    except sqlite3.IntegrityError:
        raise HTTPException(409, f"账号已存在: {body.nickname}")
    return {"ok": True}


class AccountUpdateIn(BaseModel):
    float_y: int = 100
    note: str = ""


@app.put("/api/accounts/{nickname}")
def api_update_account(nickname: str, body: AccountUpdateIn):
    update_account(db(), nickname, body.float_y, body.note)
    return {"ok": True}


@app.delete("/api/accounts/{nickname}")
def api_delete_account(nickname: str):
    delete_account(db(), nickname)
    return {"ok": True}


# ------------------------------ 方案 ------------------------------

@app.get("/api/profiles")
def api_list_profiles(task: str | None = None):
    return list_profiles(db(), task=task)


@app.post("/api/profiles")
def api_create_profile(body: ProfileIn):
    return {"id": create_profile(db(), body.name, body.task, body.account, body.hero)}


@app.post("/api/profiles/{profile_id}/copy")
def api_copy_profile(profile_id: int, body: CopyIn):
    try:
        return {"id": copy_profile(db(), profile_id, body.name)}
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.put("/api/profiles/{profile_id}")
def api_update_profile(profile_id: int, body: HeroIn):
    update_profile_hero(db(), profile_id, body.hero)
    return {"ok": True}


@app.delete("/api/profiles/{profile_id}")
def api_delete_profile(profile_id: int):
    delete_profile(db(), profile_id)
    return {"ok": True}


# ------------------------------ 补丁 ------------------------------

@app.put("/api/override")
def api_put_override(body: OverrideIn):
    upsert_override(db(), body.scope, body.path, body.value)
    return {"ok": True, "dangerous": is_dangerous(body.path)}


@app.delete("/api/override")
def api_delete_override(body: OverrideDel):
    delete_override(db(), body.scope, body.path)
    return {"ok": True}


@app.delete("/api/override/{override_id}")
def api_delete_override_by_id(override_id: int):
    delete_override_by_id(db(), override_id)
    return {"ok": True}


class OverrideReassign(BaseModel):
    scope: str


@app.post("/api/override/{override_id}/reassign")
def api_reassign_override(override_id: int, body: OverrideReassign):
    # 失效补丁重指定：把补丁改挂到别的方案/全局作用域（path 与值不变）
    conn = db()
    row = conn.execute("SELECT id FROM overrides WHERE id=?", (override_id,)).fetchone()
    if not row:
        raise HTTPException(404, "补丁不存在")
    conn.execute(
        "UPDATE overrides SET scope=?, status='active', updated_at=datetime('now','localtime') WHERE id=?",
        (body.scope, override_id),
    )
    conn.commit()
    return {"ok": True}


@app.get("/api/overrides/orphans")
def api_orphans():
    return list_orphaned_overrides(db())


# ------------------------------ 合并配置树 ------------------------------

@app.get("/api/tree")
def api_tree(task: str, profile_id: int | None = None):
    task_name = full_task_name(task)
    profile = None
    if profile_id is not None:
        profile = get_profile(db(), profile_id)
        if profile is None:
            raise HTTPException(404, f"方案不存在: {profile_id}")
    try:
        result, prov, _events = load_task_with_profile(task_name, profile, conn=db(), cfg=cfg_singleton)
    except Exception as e:
        raise HTTPException(400, f"加载任务配置失败: {e}")

    account = profile.get("account") if profile else None
    overrides = list_overrides_for(
        db(),
        task=task_key_of(task_name),
        account=account,
        profile_id=profile_id,
    )
    active = [o for o in overrides if o["status"] == "active"]
    orphans = [o for o in overrides if o["status"] == "orphaned"]
    # 全局失效补丁也并入提示（不属本上下文但用户需感知）
    known_ids = {o["id"] for o in orphans}
    for o in list_orphaned_overrides(db()):
        if o["id"] not in known_ids:
            orphans.append(o)

    return {
        "task": task,
        "profile_id": profile_id,
        "tree": strip_meta(result),
        "prov": prov,
        "events": [
            {"path": epath, "source": esource, "value": evalue}
            for epath, esource, evalue in _events
        ],
        "overrides": active,
        "orphans": orphans,
        "heroes": scan_heroes(),
        "hero_selected": (profile.get("hero") or "") if profile else "",
    }


# ------------------------------ 方案编辑视图（5.1 前端数据源） ------------------------------

def _global_fields(tree: dict) -> dict:
    """编辑器关心的全局字段（补丁可写）：绑定模式/默认难度。"""
    return {
        "war3_bind_mode": tree.get("war3", {}).get("bind_mode"),
        "kk_bind_mode": tree.get("kk", {}).get("bind_mode"),
        "default_difficulty": tree.get("war3", {}).get("jiubing2", {}).get("game", {}).get("default_difficulty"),
    }


@app.get("/api/planview")
def api_planview(profile_id: int):
    """方案编辑视图：任务视图/英雄段/全局字段的**含补丁**与**无补丁基线**双份。

    双份设计服务保存语义：保存 = 草稿相对无补丁基线的 diff——
    有差异写字段补丁、与基线一致则删除补丁（还原继承），草稿与含补丁视图
    的差异即 dirty。hero_key 为解析后的生效英雄（方案指定或继承链天然）。
    """
    profile = get_profile(db(), profile_id)
    if profile is None:
        raise HTTPException(404, f"方案不存在: {profile_id}")
    task_name = full_task_name(profile["task"])
    try:
        merged, prov, events = load_task_with_profile(task_name, profile, conn=db(), cfg=cfg_singleton)
        base, _bp, _be = load_task_with_profile(task_name, profile, conn=None, cfg=cfg_singleton)
    except Exception as e:
        raise HTTPException(400, f"加载方案配置失败: {e}")

    hero_key = profile.get("hero") or (_find_hero_key(merged, task_name) or "")
    view = get_task_view(merged, task_name)
    base_view = get_task_view(base, task_name)

    account = profile.get("account")
    conn = db()
    overrides = list_overrides_for(
        conn, task=task_key_of(task_name), account=account, profile_id=profile_id,
    )
    # 上次修改：方案行创建时间与方案级补丁最近写入的较晚者
    row = conn.execute(
        "SELECT MAX(updated_at) FROM overrides WHERE scope = ?",
        ("profile:" + str(profile_id),),
    ).fetchone()
    last_modified = (row[0] if row and row[0] else None) or profile.get("created_at")
    conn.close()
    return {
        "profile": profile,
        "task_key": profile["task"],
        "last_modified": last_modified,
        "hero_key": hero_key,
        "view": strip_meta(view),
        "base_view": strip_meta(base_view),
        "hero": strip_meta(merged.get("hero", {})),
        "base_hero": strip_meta(base.get("hero", {})),
        "globals": _global_fields(merged),
        "base_globals": _global_fields(base),
        "prov": prov,
        "overrides": [o for o in overrides if o["status"] == "active"],
        "orphans": [o for o in overrides if o["status"] == "orphaned"],
        "events": [
            {"path": epath, "source": esource, "value": evalue}
            for epath, esource, evalue in events
        ],
    }


# ------------------------------ 方案保存（5.1 核心：草稿 diff → 补丁） ------------------------------

def _diff_values(edited, base, prefix=""):
    """递归 diff 编辑值与基线值，产出 {点路径: (新值, 基线值)}。

    语义对齐补丁模型：dict 逐键递归；list/标量整体比较——
    结构化子树（list）不同即整体替换（编辑粒度即整条路线/整个物品栏）。
    """
    out = {}
    if isinstance(edited, dict) and isinstance(base, dict):
        for k, ev in edited.items():
            path = prefix + "." + k if prefix else k
            bv = base.get(k, _MISSING)
            if bv is _MISSING:
                out[path] = (ev, None)
            elif isinstance(ev, dict) and isinstance(bv, dict):
                out.update(_diff_values(ev, bv, path))
            elif ev != bv:
                out[path] = (ev, bv)
        return out
    if edited != base:
        out[prefix] = (edited, base if base is not _MISSING else None)
    return out


class _Missing:
    pass


_MISSING = _Missing()


def _extends_chain_nodes(cfg: dict, task_name: str) -> list:
    """任务 extends 闭包链（依赖在前自身在后），只含 tasks 节点——与 get_task_view 同序。"""
    extends_map = cfg.get("_extends", {})
    chain: list = []
    seen = set()

    def walk(node: str):
        if node in seen:
            return
        seen.add(node)
        for dep in extends_map.get(node, []):
            walk(dep)
        chain.append(node)

    walk(task_name)
    return [n for n in chain if n.startswith("war3.jiubing2.tasks.")]


def _path_exists(tree: dict, path: str) -> bool:
    node = tree
    for seg in path.split("."):
        if not isinstance(node, dict) or seg not in node:
            return False
        node = node[seg]
    return True


def resolve_task_patch_path(base_tree: dict, chain: list, key_path: str) -> str:
    """视图键路径 → 补丁全路径：取**原生持有该键的最深链节点**（叶优先）。

    与迁移工具语义一致：补丁打在键所属的节点上，视图沿链合并后生效；
    链上都不存在（新增键）时兜底叶节点——校验会按类型兼容性把关。
    """
    for node in reversed(chain):
        if _path_exists(base_tree, node + "." + key_path):
            return node + "." + key_path
    return chain[-1] + "." + key_path


class PlanSaveIn(BaseModel):
    profile_id: int
    view: dict
    hero: dict
    globals: dict


# 编辑器管理的英雄段键（其余英雄数据不属编辑职责，diff 跳过）
_HERO_EDIT_KEYS = ("inventory", "stigmata", "shard", "card", "load_save")


@app.post("/api/planview/save")
def api_planview_save(body: PlanSaveIn):
    """方案保存：编辑视图相对**无补丁基线** diff，按语义落补丁或删补丁。

    - 有差异 → upsert（scope=profile:<id>），视图键解析到原生持有键的链节点；
    - 与基线一致 → 删除既有补丁（还原继承）；
    - 返回写入/删除计数与危险字段命中清单，前端据危险清单弹确认后果。
    """
    profile = get_profile(db(), body.profile_id)
    if profile is None:
        raise HTTPException(404, f"方案不存在: {body.profile_id}")
    task_name = full_task_name(profile["task"])
    try:
        base, _bp, _be = load_task_with_profile(task_name, profile, conn=None, cfg=cfg_singleton)
    except Exception as e:
        raise HTTPException(400, f"加载基线配置失败: {e}")

    base_view = get_task_view(base, task_name)
    base_hero = base.get("hero", {})
    base_globals = _global_fields(base)
    chain = _extends_chain_nodes(base, task_name)
    scope = "profile:" + str(body.profile_id)
    conn = db()

    # 收集 (path, new_value, base_value) 三元组
    ops = []

    # 1) 任务视图字段
    for key_path, (ev, bv) in _diff_values(body.view, base_view).items():
        ops.append((resolve_task_patch_path(base, chain, key_path), ev, bv))

    # 2) 英雄段（仅编辑器管理的键）：粒度化 diff——dict 递归到叶子、list 整体替换，
    # 与迁移工具产出的补丁粒度一致（hero.shard.use_index 而非整树 hero.shard）
    for k in _HERO_EDIT_KEYS:
        ev = body.hero.get(k, _MISSING)
        if ev is _MISSING:
            continue
        bv = base_hero.get(k)
        if isinstance(ev, dict) and isinstance(bv, dict):
            for key_path, (v2, b2) in _diff_values(ev, bv).items():
                ops.append(("hero." + k + "." + key_path, v2, b2))
        elif ev != bv:
            ops.append(("hero." + k, ev, bv))

    # 3) 全局字段
    _GLOBAL_PATHS = {
        "war3_bind_mode": "war3.bind_mode",
        "kk_bind_mode": "kk.bind_mode",
        "default_difficulty": "war3.jiubing2.game.default_difficulty",
    }
    for k, path in _GLOBAL_PATHS.items():
        ev = body.globals.get(k, _MISSING)
        if ev is _MISSING or ev is None:
            continue
        if ev != base_globals.get(k):
            ops.append((path, ev, base_globals.get(k)))

    # 还原检测：编辑器视图与基线一致的既有补丁须删除——
    # 汇集全部相关路径后统一判定：ops 中无差异记录的既有补丁即还原对象
    existing = {
        o["path"]: o for o in list_overrides_for(
            conn, task=task_key_of(task_name), account=profile.get("account"),
            profile_id=body.profile_id,
        )
        if o["scope"] == scope and o["status"] == "active"
    }
    op_paths = {p for p, _ev, _bv in ops}

    written, deleted, dangerous = [], [], []
    import json as _json
    for path, ev, _bv in ops:
        # 与基线一致不该出现在 ops（diff 已过滤）；既有补丁同值则跳过（真幂等，不计写入）
        ex = existing.get(path)
        if ex is not None and ex["value"] == ev:
            continue
        upsert_override(conn, scope, path, ev)
        written.append(path)
        if is_dangerous(path):
            dangerous.append(path)

    # 编辑视图未覆盖（值已还原为基线）的既有补丁 → 删除
    # 判定范围：编辑器管理面——视图键解析路径集 + 英雄键 + 全局键
    managed = set(op_paths)
    for key_path in _diff_keys(base_view):
        managed.add(resolve_task_patch_path(base, chain, key_path))
    for k in _HERO_EDIT_KEYS:
        bv = base_hero.get(k)
        if isinstance(bv, dict):
            for kp in _diff_keys(bv):
                managed.add("hero." + k + "." + kp)
        else:
            managed.add("hero." + k)
    managed.update(_GLOBAL_PATHS.values())
    for path, row in existing.items():
        if path in managed and path not in op_paths:
            delete_override(conn, scope, path)
            deleted.append(path)

    conn.close()
    return {"ok": True, "written": written, "deleted": deleted, "dangerous": dangerous}


def _diff_keys(node, prefix=""):
    """收集 dict 全部叶子键路径（还原判定的管理面枚举）。"""
    keys = []
    if isinstance(node, dict):
        for k, v in node.items():
            path = prefix + "." + k if prefix else k
            if isinstance(v, dict):
                keys.extend(_diff_keys(v, path))
            else:
                keys.append(path)
    return keys


# ------------------------------ schema 自动生成（4.1） ------------------------------

@app.get("/api/schema/{task_id}")
def api_schema(task_id: str):
    schema = generate_schema(task_id)
    if schema is None:
        raise HTTPException(404, f"任务不存在: {task_id}")
    return schema


# ------------------------------ 配置快照（5.1 前端数据源） ------------------------------

@app.get("/api/snapshot")
def api_snapshot():
    """前端编辑数据源：物品表/英雄池/场景/任务合并视图全量快照（实时构建）。"""
    return build_snapshot()


# ------------------------------ 元数据（危险字段等，4.3） ------------------------------

@app.get("/api/meta")
def api_meta():
    return {"dangerous_fields": DANGEROUS_FIELDS, "heroes": scan_heroes(), "tasks": scan_tasks()}


# ------------------------------ 导出导入（4.4） ------------------------------

@app.get("/api/export")
def api_export():
    return export_data(db())


class ImportIn(BaseModel):
    data: dict
    conflict: str = "keep"  # keep=保留现有 / overwrite=导入覆盖


@app.post("/api/import")
def api_import(body: ImportIn):
    if body.conflict not in ("keep", "overwrite"):
        raise HTTPException(400, "conflict 仅支持 keep/overwrite")
    want = "keep" if body.conflict == "keep" else "import"
    stats = import_data(db(), body.data, on_conflict=lambda _k, _key, _e, _i: want)
    return {"ok": True, "stats": stats}


# ------------------------------ 启动集成（4.5） ------------------------------

class LaunchIn(BaseModel):
    profile_id: int


@app.post("/api/launch")
def api_launch(body: LaunchIn):
    conn = db()
    profile = get_profile(conn, body.profile_id)
    if profile is None:
        raise HTTPException(404, f"方案不存在: {body.profile_id}")
    task_key = profile.get("task", "")
    try:
        return process_manager.launch(body.profile_id, profile["name"], task_key)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/processes")
def api_processes():
    return process_manager.status_all()


@app.get("/api/processes/{profile_id}")
def api_process_status(profile_id: int):
    s = process_manager.status(profile_id)
    if s is None:
        raise HTTPException(404, "无运行记录")
    return s


@app.post("/api/stop/{profile_id}")
def api_stop(profile_id: int):
    try:
        return process_manager.stop(profile_id)
    except KeyError as e:
        raise HTTPException(404, str(e))


# ------------------------------ 静态页面 ------------------------------

DIST_DIR = Path(__file__).parent / "frontend" / "dist"


@app.get("/")
def index():
    """服务 Vue 构建产物；未构建时提示先构建前端。"""
    page = DIST_DIR / "index.html"
    if not page.exists():
        raise HTTPException(503, "前端未构建：先在 config_ui/frontend 执行 npm run build")
    return FileResponse(page)


if (DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")


def main():
    import argparse
    parser = argparse.ArgumentParser(description="GameBot 配置器后端")
    parser.add_argument("--port", type=int, default=18099)
    # Electron 壳注入的访问令牌：非空时 /api 需携带 x-config-token 头或 token 查询参数
    parser.add_argument("--token", default="")
    args = parser.parse_args()
    if args.token:
        _install_token_guard(args.token)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")


def _install_token_guard(token: str):
    from fastapi import Request
    from fastapi.responses import JSONResponse

    @app.middleware("http")
    async def token_guard(request: Request, call_next):
        # 只拦 /api：页面与静态资源不鉴权（随机端口+loopback，页面本身无敏感信息）
        if request.url.path.startswith("/api"):
            ok = (
                request.headers.get("x-config-token") == token
                or request.query_params.get("token") == token
            )
            if not ok:
                return JSONResponse({"detail": "未授权"}, status_code=401)
        return await call_next(request)


if __name__ == "__main__":
    main()
