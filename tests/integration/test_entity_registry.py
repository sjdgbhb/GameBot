"""实体注册表集成测试 — 真实 TOML 全量校验与 spec 示例断言。"""

import pytest

from GameBot.config import TodoEntry, config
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
    }
    assert items.item("米奈希尔传送卷轴").id == 4 and items.item_id("menethil_scroll") == 4


def test_menethil_scroll_landing(reg):
    assert str(reg.landing("menethil_scroll")) == "menethil.resurrection_stone"
    assert str(reg.landing("forest_entrance_scroll")) == "menethil.forest_entrance"


def test_fishing_route_matches_original(reg):
    """鱼点路线：狄安娜→鱼点，走点用锚点接近数据合成，time 为未实测占位。"""
    r = reg.route("forest_city.fishing_spot")
    assert str(r.from_) == "forest_city.diana" and reg.display(r.to) == "森之城.鱼点"
    assert (r.time, r.walk_mode) == (15, 2)
    assert [(p.kind, p.data) for p in r.points] == [
        ("walk", {"mini_coords": [138, 961], "coords": [945, 462], "walk_mode": 2, "time": 15}),
    ]
    assert reg.route_todos("forest_city.fishing_spot") == [
        TodoEntry("war3.jiubing2.scenes.forest_city.edges.routes.fishing_spot", ("time",))
    ]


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
    # 传送圈落点 → 狄安娜；狄安娜 → 鱼点（无 points，缺省走锚点接近数据）
    assert {r.ref for r in reg.routes_from("forest_city.menethil_waygate")} == {"forest_city.diana"}
    assert {r.ref for r in reg.routes_from("forest_city.diana")} == {"forest_city.fishing_spot"}
    diana_route = reg.route("forest_city.diana")
    assert diana_route.points[0].data["coords"] == [936, 532]  # npc coords + walk_offset


def test_spawn_in_ingame(reg):
    assert reg.covers("局内.*", "酒馆.出生点")


def test_task_closure_builds():
    """ingame_special 闭包构建注册表并取出鱼点路线。"""
    cfg = config.load_task("war3.jiubing2.tasks.festival.ingame_special")
    assert EntityRegistry.from_cfg(cfg).route("forest_city.fishing_spot").points
