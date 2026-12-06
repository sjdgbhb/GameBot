"""任务字段元数据自动生成 — 解析 YAML 配置树提取类型/默认值/注释。

只读解析，不写回；注释提取依赖 ruamel.yaml round-trip 模式保留的注释 token。
结果按任务缓存（进程生命周期内配置树不变）。
"""

from functools import lru_cache
from pathlib import Path
from typing import Optional

from ruamel.yaml import YAML

_TASKS_DIR = Path(__file__).parent / "data" / "war3" / "jiubing2" / "tasks"
_YAML = YAML(typ="rt")
_YAML.version = (1, 2)


def _type_name(value) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "unknown"


def _token_text(token) -> str:
    """把注释 token 规整为单行文本（去掉 # 与空白）。"""
    if token is None:
        return ""
    lines = []
    for line in token.value.splitlines():
        text = line.strip()
        if text.startswith("#"):
            text = text[1:].strip()
        if text:
            lines.append(text)
    return " ".join(lines)


def _comment_of(table, key) -> str:
    """提取 YAML 键的行前/行尾注释文本（无则空串）。"""
    entry = getattr(getattr(table, "ca", None), "items", {}).get(key)
    if not entry:
        return ""
    parts = []
    for token in entry[3] or []:
        text = _token_text(token)
        if text:
            parts.append(text)
    inline = _token_text(entry[2])
    if inline:
        parts.append(inline)
    return " ".join(parts)


def _walk_fields(prefix: str, table, out: dict) -> None:
    """递归收集叶子字段：path → {type, default, comment}。表节点递归，叶子记录。"""
    for key, value in table.items():
        if str(key).startswith("_"):
            continue
        path = f"{prefix}.{key}" if prefix else str(key)
        comment = _comment_of(table, key)
        if isinstance(value, dict):
            _walk_fields(path, value, out)
        else:
            out[path] = {"type": _type_name(value), "default": value, "comment": comment}


def scan_task_ids() -> list[str]:
    """扫描任务目录返回任务 id 列表（组.文件名）。"""
    ids = []
    if not _TASKS_DIR.exists():
        return ids
    for group in sorted(_TASKS_DIR.iterdir()):
        if not group.is_dir():
            continue
        for f in sorted(group.glob("*.yaml")):
            ids.append(f"{group.name}.{f.stem}")
    return ids


@lru_cache(maxsize=64)
def generate_schema(task_id: str) -> Optional[dict]:
    """生成任务字段元数据：{task, fields: {path: {type, default, comment}}}。

    只解析任务自身 YAML（不沿继承链展开——继承值由合并视图 API 提供，
    schema 表达的是"该任务有哪些可配字段"的出厂形状）。
    """
    group, _, stem = task_id.partition(".")
    path = _TASKS_DIR / group / f"{stem}.yaml"
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as f:
        doc = _YAML.load(f) or {}
    fields: dict = {}
    this = doc.get("this")
    if this is not None:
        _walk_fields("", this, fields)
    # 任务参数通常集中在 task 段，也一并纳入
    task_sec = doc.get("task")
    if task_sec is not None:
        _walk_fields("task", task_sec, fields)
    return {"task": task_id, "fields": fields}
