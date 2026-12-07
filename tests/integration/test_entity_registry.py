"""实体注册表集成测试 — 真实 YAML 全量校验与 spec 示例断言。"""

import pytest

from GameBot.config import config
from GameBot.runner.business.war3.jiubing2.entity_registry import EntityRegistry, ItemTable

pytestmark = [pytest.mark.integration]


@pytest.fixture(scope="module")
def reg():
    return EntityRegistry.load_all()


def test_load_all_passes(reg):
    assert {"tavern", "menethil", "forest_city", "palace", "blackstone_city", "kami_village", "wind_dragon"} <= set(
        reg.scenes
    )
    assert set(reg.layers) == {"kk_room", "ingame"}


def test_full_item_table():
    """对完整 items 表构建（web 与 load_task 共用同一张表，冲突在这里拦住）。"""
    items = ItemTable.from_cfg(config.load_task("war3.jiubing2"))
    assert {i.key for i in items} == {
        "pickup",
        "hp_potion",
        "mp_potion",
        "invincible",
        "menethil_scroll",
        "forest_entrance_scroll",
        "blink_dagger",
        "fishing_rod",
        "crystal",
        "pet_food",
        "kami_village_scroll",
    }
    assert items.item("米奈希尔传送卷轴").id == 4 and items.item_id("menethil_scroll") == 4


def test_menethil_scroll_landing(reg):
    assert str(reg.landing("menethil_scroll")) == "menethil.resurrection_stone"
    assert str(reg.landing("forest_entrance_scroll")) == "menethil.forest_entrance"


def test_fishing_route_matches_original(reg):
    """鱼点路线：传送圈→鱼点，走点用锚点接近数据合成。"""
    r = reg.route("forest_city.menethil_waygate_to_fishing_spot")
    assert str(r.from_) == "forest_city.menethil_waygate" and reg.display(r.to) == "森之城.鱼点"
    assert (r.time, r.walk_mode) == (15, 2)
    assert [(p.kind, p.data) for p in r.points] == [
        ("walk", {"mini_coords": [138, 961], "coords": [945, 462], "walk_mode": 2, "time": 15}),
    ]
    assert reg.route_todos("forest_city.menethil_waygate_to_fishing_spot") == []


def test_teleport_edges(reg):
    """传送边双向互指：menethil.forest_waygate ↔ forest_city.menethil_waygate，
    menethil.palace_waygate ↔ palace.menethil_waygate；复活石技能板为枢纽边。"""
    assert str(reg.teleport_to("menethil.forest_waygate")) == "forest_city.menethil_waygate"
    assert str(reg.teleport_to("forest_city.menethil_waygate")) == "menethil.forest_waygate"
    assert str(reg.teleport_to("menethil.palace_waygate")) == "palace.menethil_waygate"
    assert str(reg.teleport_to("palace.menethil_waygate")) == "menethil.palace_waygate"


def test_scene_anchors(reg):
    """锚点统一在 anchors 列出（实体记录：位置+交互数据一体），与同键 edges.teleport 条目关联。"""
    assert str(reg.parse_state("森之城.狄安娜")) == "forest_city.diana"
    assert str(reg.parse_state("blackstone_city.stigmata")) == "blackstone_city.stigmata"
    assert str(reg.parse_state("米奈希尔.远古森林外围入口（传送圈）")) == "menethil.forest_waygate"
    assert str(reg.parse_state("森之城.森之城传送圈")) == "forest_city.menethil_waygate"


def test_routes_from(reg):
    # 传送圈落点 → 狄安娜/鱼点（钓鱼路线统一从传送圈重置位置出发，不依赖狄安娜）
    assert {r.ref for r in reg.routes_from("forest_city.menethil_waygate")} == {
        "forest_city.menethil_waygate_to_diana",
        "forest_city.menethil_waygate_to_fishing_spot",
    }
    assert reg.routes_from("forest_city.diana") == []
    diana_route = reg.route("forest_city.menethil_waygate_to_diana")
    assert diana_route.points[0].data["coords"] == [936, 532]  # npc coords + walk_offset


def test_spawn_in_ingame(reg):
    assert reg.covers("局内.*", "酒馆.出生点")


def test_task_closure_builds():
    """ingame_special 闭包构建注册表并取出鱼点路线。"""
    cfg = config.load_task("war3.jiubing2.tasks.festival.ingame_special")
    assert EntityRegistry.from_cfg(cfg).route("forest_city.menethil_waygate_to_fishing_spot").points


def test_real_navigation_paths(reg):
    """真实拓扑应能自动组成三条鱼点、进森之城与进皇宫路径（无需任务内 steps）。"""
    forest = reg.find_path("ingame.*", "forest_city.fishing_spot", allowed_items={"forest_entrance_scroll"})
    assert [(e.kind, e.ref) for e in forest.edges] == [
        ("item", "forest_entrance_scroll"),
        ("route", "menethil.forest_entrance_to_forest_waygate"),
        ("teleport", "menethil.forest_waygate"),
        ("route", "forest_city.menethil_waygate_to_fishing_spot"),
    ]

    menethil = reg.find_path("ingame.*", "menethil.fishing_spot", allowed_items={"menethil_scroll"})
    assert [(e.kind, e.ref) for e in menethil.edges] == [
        ("item", "menethil_scroll"),
        ("route", "menethil.resurrection_stone_to_fishing_spot"),
    ]

    kami = reg.find_path("ingame.*", "kami_village.fishing_spot", allowed_items={"kami_village_scroll"})
    assert [(e.kind, e.ref) for e in kami.edges] == [
        ("item", "kami_village_scroll"),
        ("route", "kami_village.kami_landing_to_fishing_spot"),
    ]

    transfer = reg.find_path("blackstone_city.*", "forest_city.*", allowed_items={"forest_entrance_scroll"})
    assert [(e.kind, e.ref) for e in transfer.edges] == [
        ("item", "forest_entrance_scroll"),
        ("route", "menethil.forest_entrance_to_forest_waygate"),
        ("teleport", "menethil.forest_waygate"),
    ]

    palace = reg.find_path("ingame.*", "palace.menethil_waygate", allowed_items={"menethil_scroll"})
    assert [(e.kind, e.ref) for e in palace.edges] == [
        ("item", "menethil_scroll"),
        ("route", "menethil.resurrection_stone_to_palace_waygate"),
        ("teleport", "menethil.palace_waygate"),
    ]
