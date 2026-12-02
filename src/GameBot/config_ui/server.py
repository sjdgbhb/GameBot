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
    update_profile_hero,
    upsert_override,
)
from GameBot.config.store.repo import get_profile
from GameBot.config.system.core import config as cfg_singleton
from GameBot.config.schema_gen import generate_schema
from GameBot.config_ui.snapshot import build_snapshot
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
    uvicorn.run(app, host="127.0.0.1", port=18099, log_level="info")


if __name__ == "__main__":
    main()
