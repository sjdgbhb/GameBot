"""测试共用的物品定义表（镜像 jiubing2.yaml items 全字段，测试不读真实 YAML）。

注意：本表须与 src/GameBot/config/data/war3/jiubing2/jiubing2.yaml 的 items 段保持同步，
改动真实物品表后记得同步此处。
"""

import copy

JIUBING2_ITEMS = [
    {"id": 0, "key": "pickup", "name": "拾取", "cd": 0},
    {"id": 1, "key": "hp_potion", "name": "血瓶", "cd": 32, "cd_group": "consumable_hp"},
    {"id": 2, "key": "mp_potion", "name": "蓝瓶", "cd": 15, "cd_group": "consumable_mp"},
    {"id": 3, "key": "invincible", "name": "无敌", "cd": 62},
    {
        "id": 4,
        "key": "menethil_scroll",
        "name": "米奈希尔传送卷轴",
        "cd": 32,
        "delay": 4,
        "cd_group": "teleport_scroll",
        "landing": "menethil.resurrection_stone",
    },
    {
        "id": 5,
        "key": "forest_entrance_scroll",
        "name": "远古森林外围入口传送卷轴",
        "cd": 32,
        "delay": 4,
        "cd_group": "teleport_scroll",
        "landing": "menethil.forest_entrance",
    },
    {"id": 6, "key": "blink_dagger", "name": "跳刀", "cd": 62},
    {"id": 7, "key": "fishing_rod", "name": "鱼竿", "cd": 3},
    {"id": 8, "key": "crystal", "name": "水晶（黄）", "cd": 62, "cd_group": "crystal"},
    {"id": 9, "key": "pet_food", "name": "宠物食物", "cd": 0},
    {
        "id": 10,
        "key": "kami_village_scroll",
        "name": "卡米村传送卷轴",
        "cd": 32,
        "delay": 4,
        "cd_group": "teleport_scroll",
        "landing": "kami_village.kami_landing",
    },
]


def with_items(cfg: dict = None) -> dict:
    """返回补上 war3.jiubing2.items 的 cfg（原地修改并返回，cfg 为 None 时新建）。"""
    cfg = {} if cfg is None else cfg
    cfg.setdefault("war3", {}).setdefault("jiubing2", {})["items"] = copy.deepcopy(JIUBING2_ITEMS)
    return cfg
