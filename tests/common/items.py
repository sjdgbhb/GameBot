"""测试共用的物品定义表（与 jiubing2.toml items 的 id/key 一致，测试不读真实 TOML）。"""

import copy

JIUBING2_ITEMS = [
    {"id": 0, "key": "pickup", "name": "拾取", "cd": 0},
    {"id": 1, "key": "hp_potion", "name": "血瓶", "cd": 60},
    {"id": 2, "key": "mp_potion", "name": "蓝瓶", "cd": 60},
    {"id": 3, "key": "invincible", "name": "无敌", "cd": 60},
    {
        "id": 4,
        "key": "menethil_scroll",
        "name": "米奈希尔传送卷轴",
        "cd": 30,
        "landing": "menethil.landing",
        "aliases": ["米奈希尔传送券"],
    },
    {
        "id": 5,
        "key": "forest_entrance_scroll",
        "name": "远古森林外围入口传送卷轴",
        "cd": 30,
        "landing": "menethil.forest_entrance",
    },
    {"id": 6, "key": "blink_dagger", "name": "跳刀", "cd": 60},
    {"id": 7, "key": "fishing_rod", "name": "鱼竿", "cd": 0},
    {"id": 8, "key": "crystal", "name": "水晶", "cd": 60},
    {"id": 9, "key": "pet_food", "name": "宠物食物", "cd": 60},
]


def with_items(cfg: dict = None) -> dict:
    """返回补上 war3.jiubing2.items 的 cfg（原地修改并返回，cfg 为 None 时新建）。"""
    cfg = {} if cfg is None else cfg
    cfg.setdefault("war3", {}).setdefault("jiubing2", {})["items"] = copy.deepcopy(JIUBING2_ITEMS)
    return cfg
