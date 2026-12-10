"""配置器真实数据快照导出——从 YAML 继承链合并结果生成前端原型可用的 JSON。

定位：
- 原型阶段：CLI 把快照写进 frontend/src/store/snapshot.json，mock store 直接消费，
  消灭手抄 mock 数据（手抄与真实配置漂移是原型返工的主要来源）；
- 后端阶段：build_snapshot() 即合并视图 API 的数据源雏形，UI 无关、可单测。

导出内容：
- items：物品表全集（jiubing2.yaml items），need_target 为配置器编辑元数据；
- heroes：heroes/ 下全部英雄定义（物品栏/技能池/圣痕/卡牌/神碎），含空池 stub；
- scenes：场景 key→中文名；
- game：难度关键词与默认难度；
- tasks：各原型任务的合并任务视图（get_task_view 深合并结果，points 为 route 引用注入产物）。
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from GameBot.config import Config, get_task_view

# 需要落点坐标的物品（跳刀类）。物品表本身无此元数据——
# 业务侧靠路线点 action 是否带 coords 表达；配置器编辑器需要静态标注驱动表单，
# 新添同类物品时在此登记。
_NEED_TARGET_ITEM_KEYS = {"blink_dagger"}

# 原型覆盖的任务：key 为前端任务类型标识，value 为完整任务节点名
_SNAPSHOT_TASKS = {
    "endless": "war3.jiubing2.tasks.endless.endless",
    "endless_single": "war3.jiubing2.tasks.endless.endless_single",
    "patrol_loot": "war3.jiubing2.tasks.others.patrol_loot",
    "fishing": "war3.jiubing2.tasks.others.fishing",
    "fishing_planning": "war3.jiubing2.tasks.others.fishing_planning",
    "upgrade_stigmata": "war3.jiubing2.tasks.others.upgrade_stigmata",
    "paladin_wind_dragon": "war3.jiubing2.tasks.wind_dragon.paladin_wind_dragon",
    "wind_dragon": "war3.jiubing2.tasks.wind_dragon.wind_dragon",
    "game_count": "war3.jiubing2.tasks.others.game_count",
    "timed_quit": "war3.jiubing2.tasks.others.timed_quit",
    "daily_reputation": "war3.jiubing2.tasks.reputation.daily_reputation",
    "ingame_special": "war3.jiubing2.tasks.festival.ingame_special",
    "personal": "war3.jiubing2.tasks.achievements.personal",
}

_HERO_NS = "war3.jiubing2.heroes."


def _heroes_dir() -> Path:
    return Path(__file__).parent.parent / "config" / "data" / "war3" / "jiubing2" / "heroes"


def _hero_keys() -> List[str]:
    return sorted(p.stem for p in _heroes_dir().glob("*.yaml"))


def _find_hero_key(cfg: dict, task_name: str) -> Optional[str]:
    """从任务 extends 闭包中找当前生效的英雄节点 key（闭包内后出现的覆盖前者）。"""
    extends_map = cfg.get("_extends", {})
    # 深度优先收集闭包（顺序即解析顺序，后者覆盖前者）
    closure: List[str] = []
    seen = set()

    def walk(node: str) -> None:
        if node in seen:
            return
        seen.add(node)
        for dep in extends_map.get(node, []):
            walk(dep)
        closure.append(node)

    walk(task_name)
    hero_nodes = [n for n in closure if n.startswith(_HERO_NS)]
    if not hero_nodes:
        return None
    return hero_nodes[-1][len(_HERO_NS) :]


def _export_hero(cfg: dict) -> Dict[str, Any]:
    """从已加载英雄配置的 cfg 提取配置器需要的英雄段；英雄无关任务返回空段。"""
    h = cfg.get("hero", {})
    return {
        "name": h.get("name", ""),
        "floor_key": h.get("floor_key", ""),
        "load_save": h.get("load_save", ""),
        "inventory": h.get("inventory") or [],
        "skills": h.get("skills") or [],
        "stigmata": h.get("stigmata") or {},
        "card": h.get("card") or {},
        "shard": h.get("shard") or {},
    }


def build_snapshot() -> Dict[str, Any]:
    """构建完整快照（纯内存操作，不写库不碰窗口）。"""
    heroes: Dict[str, Any] = {}
    items: List[dict] = []
    scenes: List[dict] = []
    game: Dict[str, Any] = {}

    for key in _hero_keys():
        cfg = Config().load_task(_HERO_NS + key)
        heroes[key] = _export_hero(cfg)
        if not items:
            jb = cfg["war3"]["jiubing2"]
            items = [{**it, "need_target": it["key"] in _NEED_TARGET_ITEM_KEYS} for it in jb["items"]]
            game = {
                "difficulty_keywords": jb["difficulty"].get("keywords", []),
            }

    # 场景清单：扫描 scenes 目录逐文件加载（任务闭包只含用到的场景，不全）
    scenes_dir = _heroes_dir().parent / "scenes"
    for p in sorted(scenes_dir.glob("*.yaml")):
        cfg = Config().load_task(f"war3.jiubing2.scenes.{p.stem}")
        node = cfg.get("war3", {}).get("jiubing2", {}).get("scenes", {}).get(p.stem, {})
        scenes.append({"key": p.stem, "name": node.get("name", p.stem)})

    # 原子任务目录：UI 用 scene_key 按城市过滤可替换任务，用 route 作为默认路线。
    # 新原子任务仍需在 runner atomic registry 注册；这里只暴露配置事实，不做前端硬编码映射。
    atomic_tasks: List[dict] = []
    atomic_dir = _heroes_dir().parent / "tasks" / "atomic"
    scene_ns = "war3.jiubing2.scenes."
    for p in sorted(atomic_dir.glob("*.yaml")):
        key = p.stem
        task_name = f"war3.jiubing2.tasks.atomic.{key}"
        cfg = Config().load_task(task_name)
        view = get_task_view(cfg, task_name)
        extends_map = cfg.get("_extends", {})
        closure: List[str] = []
        seen = set()

        def walk(node: str) -> None:
            if node in seen:
                return
            seen.add(node)
            for dep in extends_map.get(node, []):
                walk(dep)
            closure.append(node)

        walk(task_name)
        scene_nodes = [n for n in closure if n.startswith(scene_ns)]
        atomic_tasks.append(
            {
                "key": key,
                "name": view.get("name", key),
                "scene_key": scene_nodes[-1][len(scene_ns) :] if scene_nodes else "",
                "route": view.get("route", ""),
                "npc_anchor": view.get("npc_anchor", ""),
            }
        )

    tasks: Dict[str, Any] = {}
    for type_key, task_name in _SNAPSHOT_TASKS.items():
        cfg = Config().load_task(task_name)
        view = get_task_view(cfg, task_name)
        # 原子任务在编排配置里只存 key；UI 面向用户必须显示 YAML 中文名。
        # 名称从继承闭包中的 atomic 任务视图补齐，不新增前端硬编码映射。
        atomic_defs = cfg.get("war3", {}).get("jiubing2", {}).get("tasks", {}).get("atomic", {})

        def enrich_atomic_names(node):
            """递归补齐编排中的原子任务中文名（支持个人成就与声望 variants 嵌套）。"""
            if isinstance(node, dict):
                key = node.get("key")
                if key in atomic_defs:
                    node["name"] = atomic_defs[key].get("name", key)
                for value in node.values():
                    enrich_atomic_names(value)
            elif isinstance(node, list):
                for item in node:
                    enrich_atomic_names(item)

        enrich_atomic_names(view.get("orchestration", {}))
        hero_key = _find_hero_key(cfg, task_name)
        tasks[type_key] = {
            "task": task_name,
            "name": view.get("name", type_key),
            "hero_key": hero_key,
            "hero_name": cfg.get("hero", {}).get("name", ""),
            "view": view,
            # 绑定模式（前后台）：war3/kk 两段链上合并终值
            "bind_mode": {
                "war3": cfg.get("war3", {}).get("bind_mode", "foreground"),
                "kk": cfg.get("kk", {}).get("bind_mode", "foreground"),
            },
            # 英雄段合并结果（任务/英雄链覆盖后的最终值：物品栏/圣痕/卡牌/神碎）
            "hero": _export_hero(cfg),
        }

    return {
        "version": 1,
        "items": items,
        "heroes": heroes,
        "scenes": scenes,
        "atomic_tasks": atomic_tasks,
        "game": game,
        "tasks": tasks,
    }


def dump(path: Optional[Path] = None) -> Path:
    """导出快照 JSON（默认写进前端 store 目录）。"""
    out = path or (Path(__file__).parent / "frontend" / "src" / "store" / "snapshot.json")
    snap = build_snapshot()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    target = dump(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    print(f"快照已导出: {target}")
