"""配置器真实数据快照导出——从 TOML 继承链合并结果生成前端原型可用的 JSON。

定位：
- 原型阶段：CLI 把快照写进 frontend/src/store/snapshot.json，mock store 直接消费，
  消灭手抄 mock 数据（手抄与真实配置漂移是原型返工的主要来源）；
- 后端阶段：build_snapshot() 即合并视图 API 的数据源雏形，UI 无关、可单测。

导出内容：
- items：物品表全集（jiubing2.toml items），need_target 为配置器编辑元数据；
- heroes：heroes/ 下全部英雄定义（物品栏/技能池/圣痕/卡牌/神碎），含空池 stub；
- scenes：场景 key→中文名；
- game：难度关键词与默认难度；
- tasks：各原型任务的合并任务视图（get_task_view 深合并结果，含 points/route_presets）。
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
    "upgrade_stigmata": "war3.jiubing2.tasks.others.upgrade_stigmata",
    "paladin_wind_dragon": "war3.jiubing2.tasks.wind_dragon.paladin_wind_dragon",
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
    return sorted(p.stem for p in _heroes_dir().glob("*.toml"))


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
    return hero_nodes[-1][len(_HERO_NS):]


def _export_hero(cfg: dict) -> Dict[str, Any]:
    """从已加载英雄配置的 cfg 提取配置器需要的英雄段。"""
    h = cfg["hero"]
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
            items = [
                {**it, "need_target": it["key"] in _NEED_TARGET_ITEM_KEYS}
                for it in jb["items"]
            ]
            game = {
                "difficulty_keywords": jb["difficulty"].get("keywords", []),
            }

    # 场景清单：扫描 scenes 目录逐文件加载（任务闭包只含用到的场景，不全）
    scenes_dir = _heroes_dir().parent / "scenes"
    for p in sorted(scenes_dir.glob("*.toml")):
        cfg = Config().load_task(f"war3.jiubing2.scenes.{p.stem}")
        node = cfg.get("war3", {}).get("jiubing2", {}).get("scenes", {}).get(p.stem, {})
        scenes.append({"key": p.stem, "name": node.get("name", p.stem)})

    tasks: Dict[str, Any] = {}
    for type_key, task_name in _SNAPSHOT_TASKS.items():
        cfg = Config().load_task(task_name)
        view = get_task_view(cfg, task_name)
        hero_key = _find_hero_key(cfg, task_name)
        tasks[type_key] = {
            "task": task_name,
            "name": view.get("name", type_key),
            "hero_key": hero_key,
            "hero_name": cfg["hero"].get("name", ""),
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
        "game": game,
        "tasks": tasks,
    }


def dump(path: Optional[Path] = None) -> Path:
    """导出快照 JSON（默认写进前端 store 目录）。"""
    out = path or (
        Path(__file__).parent / "frontend" / "src" / "store" / "snapshot.json"
    )
    snap = build_snapshot()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return out


if __name__ == "__main__":
    target = dump(Path(sys.argv[1]) if len(sys.argv) > 1 else None)
    print(f"快照已导出: {target}")
