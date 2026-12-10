"""出厂世界事实索引与用户层命名冲突校验。"""

from pathlib import Path
from typing import Optional

from .system.yaml_io import load_yaml


def _default_config_dir() -> Path:
    return Path(__file__).parent / "data"


def load_system_world_fact_index(config_dir: Optional[Path] = None) -> dict:
    """扫描出厂 scenes/*.yaml，返回 {(kind, 全定位id): 摘要}。"""
    root = Path(config_dir) if config_dir is not None else _default_config_dir()
    scenes_dir = root / "war3" / "jiubing2" / "scenes"
    facts = {}
    if not scenes_dir.exists():
        return facts
    for path in sorted(scenes_dir.glob("*.yaml")):
        scene_id = path.stem
        try:
            raw = load_yaml(path)
        except Exception:
            continue
        node = raw.get("this") if isinstance(raw, dict) else None
        if not isinstance(node, dict):
            node = (
                raw.get("war3", {}).get("jiubing2", {}).get("scenes", {}).get(scene_id, {})
                if isinstance(raw, dict)
                else {}
            )
        if not isinstance(node, dict):
            continue
        for aid in node.get("anchors") or {}:
            facts[("anchor", f"{scene_id}.{aid}")] = {"scene": scene_id, "file": str(path)}
        for rid in (node.get("edges") or {}).get("routes") or {}:
            facts[("movement_fact", f"{scene_id}.{rid}")] = {"scene": scene_id, "file": str(path)}
    return facts


def assert_world_fact_identity_available(
    conn,
    kind: str,
    fact_id: str,
    *,
    fork: bool = False,
    forked_from: Optional[str] = None,
    system_facts: Optional[dict] = None,
) -> Optional[str]:
    """校验用户事实写入身份，返回最终 forked_from。

    出厂事实只读：同 id 新增默认报错；只有显式 fork 才允许生成用户覆盖副本。
    已存在的 fork 副本后续编辑不需要重复传 fork。
    """
    index = load_system_world_fact_index() if system_facts is None else system_facts
    row = conn.execute("SELECT forked_from FROM world_facts WHERE kind=? AND id=?", (kind, fact_id)).fetchone()
    existing_fork = row[0] if row else None
    if (kind, fact_id) in index:
        already_forked = existing_fork == fact_id
        if not fork and not already_forked and forked_from != fact_id:
            raise ValueError(f"世界事实 {fact_id!r} 与出厂只读事实冲突；如需覆盖请显式 fork")
        return fact_id
    if forked_from is not None:
        return forked_from
    return existing_fork
