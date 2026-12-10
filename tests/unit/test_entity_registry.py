"""实体注册表单元测试 — ItemTable / EntityRegistry（内存 cfg，不读 YAML）。"""

import copy
import subprocess
import sys

import pytest

from GameBot.config import TodoEntry
from GameBot.runner.business.war3.jiubing2.entity_registry import (
    EntityRegistry,
    EntityRegistryError,
    ItemTable,
    SceneUnavailableError,
    State,
)

pytestmark = [pytest.mark.unit]

# 镜像 jiubing2.yaml items 全字段（index == id），改动真实物品表后须同步；
# aliases 等真实配置未用的字段由各测试自行注入
ITEMS = [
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

WAYGATE = {
    "desc": "远古森林外围入口（传送圈）",
    "trigger": "walk",
    "walk_mode": 2,
    "time": 2,
    "to": "forest_city.menethil_waygate",
}

SCENES = {
    "tavern": {"name": "酒馆", "layer": "ingame", "anchors": {"spawn": {"name": "出生点"}}},
    "menethil": {
        "name": "米奈希尔",
        "layer": "ingame",
        "anchors": {
            "resurrection_stone": {"name": "复活石", "mini_coords": [291, 931], "coords": [687, 506]},
            "forest_entrance": {"name": "森林入口"},
            "forest_waygate": {"mini_coords": [161, 931], "coords": [790, 532]},
            "palace_waygate": {"name": "皇宫传送圈", "mini_coords": [287, 928], "coords": [1711, 433]},
        },
        "edges": {
            "teleport": {
                "forest_waygate": WAYGATE,
                "palace_waygate": {"trigger": "walk", "walk_mode": 2, "time": 2, "to": "palace.menethil_waygate"},
            },
            "routes": {
                "resurrection_stone": {
                    "from": "menethil.*",
                    "to": "menethil.resurrection_stone",
                    "time": 2,
                    "walk_mode": 2,
                },
            },
        },
    },
    "forest_city": {
        "name": "森之城",
        "layer": "ingame",
        "anchors": {
            "fishing_spot": {
                "name": "鱼点",
                "desc": "森之城钓鱼点",
                "tags": ["fishing_spot"],
                "mini_coords": [138, 961],
                "coords": [945, 462],
            },
            "diana": {
                "name": "狄安娜",
                "desc": "月之女祭司狄安娜",
                "mini_coords": [230, 986],
                "coords": [936, 432],
                "walk_offset": [0, 100],
                "skills": {"swift_beast": {"grid": [1, 1], "action": "quest"}},
            },
            "menethil_waygate": {"mini_coords": [260, 993], "coords": [1326, 280]},
        },
        "edges": {
            "teleport": {
                "menethil_waygate": {
                    "desc": "森之城传送圈",
                    "trigger": "walk",
                    "walk_mode": 2,
                    "time": 2,
                    "to": "menethil.forest_waygate",
                }
            },
            "routes": {
                "menethil_waygate_to_diana": {
                    "from": "forest_city.menethil_waygate",
                    "to": "forest_city.diana",
                    "time": 5,
                    "walk_mode": 2,
                },
                "diana_to_fishing_spot": {
                    "from": "forest_city.diana",
                    "to": "forest_city.fishing_spot",
                    "time": 15,
                    "walk_mode": 2,
                },
            },
        },
    },
    "kami_village": {
        "name": "卡米村",
        "layer": "ingame",
        "anchors": {
            "kami_landing": {"name": "卡米村传送落点", "desc": "卡米村传送卷轴落点附近"},
        },
    },
    "blackstone_city": {
        "name": "黑石城",
        "layer": "ingame",
        "anchors": {
            "guard_captain": {
                "name": "守卫队长",
                "desc": "黑石城守卫队长",
                "mini_coords": [254, 867],
                "coords": [1018, 369],
                "walk_offset": [-100, 0],
            },
            "stigmata": {"name": "圣痕", "desc": "圣痕npc", "mini_coords": [209, 887], "coords": [1096, 339]},
        },
    },
    "palace": {
        "name": "皇宫",
        "layer": "ingame",
        "anchors": {"menethil_waygate": {"name": "米奈希尔传送圈"}},
        "edges": {"teleport": {"menethil_waygate": {"trigger": "walk", "time": 2, "to": "menethil.palace_waygate"}}},
    },
}

LAYERS = {"kk_room": {"name": "KK房间"}, "ingame": {"name": "局内"}}


def make_cfg(items=None, scenes=None, layers=None, drop=(), edges=None):
    j2 = {
        "items": copy.deepcopy(ITEMS if items is None else items),
        "layers": copy.deepcopy(LAYERS if layers is None else layers),
        "scenes": copy.deepcopy(SCENES if scenes is None else scenes),
    }
    if edges:
        j2["edges"] = copy.deepcopy(edges)
    for sid in drop:
        j2["scenes"].pop(sid)
    return {"war3": {"jiubing2": j2}}


@pytest.fixture
def reg():
    return EntityRegistry.from_cfg(make_cfg())


# ── 物品 ─────────────────────────────────────────────────


class TestItemTable:
    def test_item_lookup_all_forms(self):
        t = ItemTable.from_cfg(make_cfg())
        for ref in ("menethil_scroll", "米奈希尔传送卷轴", 4, "4"):
            assert t.item(ref).key == "menethil_scroll"
        assert t.item_id("fishing_rod") == 7
        assert t.item_by_id(9).name == "宠物食物"

    def test_scroll_with_landing(self, reg):
        item = reg.items.item("menethil_scroll")
        assert (item.id, item.name, item.cd, item.delay) == (4, "米奈希尔传送卷轴", 32, 4)
        st = reg.landing("menethil_scroll")
        assert str(st) == "menethil.resurrection_stone" and reg.display(st) == "米奈希尔.复活石"
        assert reg.landing("fishing_rod") is None

    def test_unknown_item(self):
        t = ItemTable.from_cfg(make_cfg())
        with pytest.raises(EntityRegistryError, match="no_such_item"):
            t.item("no_such_item")
        with pytest.raises(EntityRegistryError):
            t.item_by_id(99)

    @pytest.mark.parametrize("items", [None, []])
    def test_items_missing(self, items):
        with pytest.raises(EntityRegistryError, match="war3.jiubing2.items"):
            ItemTable.from_cfg({"war3": {"jiubing2": {} if items is None else {"items": items}}})

    @pytest.mark.parametrize(
        "patch, msg",
        [
            ({"key": None}, "缺少 key"),
            ({"key": "Bad-Key"}, "非法"),
            ({"cd": -1}, "非负"),
            ({"delay": -1}, "非负"),
        ],
    )
    def test_bad_fields(self, patch, msg):
        items = copy.deepcopy(ITEMS)
        items[7].update(patch)
        if patch.get("key") is None and "key" in patch:
            del items[7]["key"]
        with pytest.raises(EntityRegistryError) as ei:
            ItemTable(items)
        assert msg in str(ei.value) and "id=7" in str(ei.value) and "鱼竿" in str(ei.value)

    def test_missing_cd(self):
        items = copy.deepcopy(ITEMS)
        del items[7]["cd"]
        with pytest.raises(EntityRegistryError, match="缺少 cd"):
            ItemTable(items)

    def test_name_conflict(self):
        items = copy.deepcopy(ITEMS)
        items[9]["name"] = "鱼竿"
        with pytest.raises(EntityRegistryError) as ei:
            ItemTable(items)
        assert "fishing_rod" in str(ei.value) and "pet_food" in str(ei.value)

    def test_alias_conflicts_with_name(self):
        items = copy.deepcopy(ITEMS)
        items[9]["aliases"] = ["鱼竿"]
        with pytest.raises(EntityRegistryError, match="fishing_rod.*pet_food"):
            ItemTable(items)

    def test_name_with_separator(self):
        items = copy.deepcopy(ITEMS)
        items[7]["name"] = "鱼 竿"
        with pytest.raises(EntityRegistryError, match="非法字符"):
            ItemTable(items)

    def test_rename_keeps_key_and_alias(self):
        """显示名改名、旧名进 aliases 后，按 key 与旧名都能找到。"""
        items = copy.deepcopy(ITEMS)
        items[9].update(name="宠物口粮", aliases=["宠物食物"])
        t = ItemTable(items)
        assert t.item_id("pet_food") == 9 and t.item("宠物食物").id == 9

    def test_item_todos(self, reg):
        assert reg.item_todos("kami_village_scroll") == []
        assert reg.items.item("menethil_scroll").cd == 32
        assert reg.item_todos("fishing_rod") == []

    def test_shared_cooldown_group(self):
        items = copy.deepcopy(ITEMS)
        items.append({"id": 11, "key": "crystal_blue", "name": "水晶（蓝）", "cd": 62, "cd_group": "crystal"})
        table = ItemTable(items)
        assert table.cooldown_key("crystal") == "crystal"
        assert table.shares_cooldown("crystal", "crystal_blue")
        assert table.cooldown_key("hp_potion") == "consumable_hp"
        assert not table.shares_cooldown("hp_potion", "mp_potion")
        assert table.cooldown_key("menethil_scroll") == "teleport_scroll"
        assert table.shares_cooldown("menethil_scroll", "kami_village_scroll")
        assert not table.shares_cooldown("menethil_scroll", "crystal")


class TestLanding:
    def test_landing_unknown_anchor(self):
        items = copy.deepcopy(ITEMS)
        items[4]["landing"] = "menethil.no_anchor"
        with pytest.raises(EntityRegistryError) as ei:
            EntityRegistry.from_cfg(make_cfg(items=items))
        assert "menethil_scroll" in str(ei.value) and "menethil.no_anchor" in str(ei.value)

    def test_landing_out_of_closure_deferred(self):
        reg = EntityRegistry.from_cfg(make_cfg(drop=("menethil",)))
        with pytest.raises(SceneUnavailableError, match="war3.jiubing2.scenes.menethil"):
            reg.landing("menethil_scroll")


# ── 层级与场景 ───────────────────────────────────────────


class TestLayersAndScenes:
    def test_bare_layer(self, reg):
        assert reg.parse_state("KK房间") == State("bare", "kk_room")
        assert reg.parse_state("kk_room") == State("bare", "kk_room")

    def test_layer_with_scenes_alone(self, reg):
        with pytest.raises(EntityRegistryError, match=r"局内\.\*"):
            reg.parse_state("局内")

    def test_layer_no_anchor(self, reg):
        with pytest.raises(EntityRegistryError, match="酒馆.出生点"):
            reg.parse_state("局内.出生点")

    def test_bare_layer_region_rejected(self, reg):
        with pytest.raises(EntityRegistryError, match="直接写"):
            reg.parse_state("KK房间.*")

    def test_layer_with_anchors_rejected(self):
        layers = copy.deepcopy(LAYERS)
        layers["ingame"]["anchors"] = {"spawn": {"name": "出生点"}}
        with pytest.raises(EntityRegistryError, match="不得挂锚点"):
            EntityRegistry.from_cfg(make_cfg(layers=layers))

    def test_npc_anchor_inherits_desc(self, reg):
        assert reg.anchor("森之城.狄安娜").desc == "月之女祭司狄安娜"
        assert reg.anchor("forest_city.fishing_spot").desc == "森之城钓鱼点"

    def test_spawn_in_tavern(self, reg):
        st = reg.parse_state("酒馆.出生点")
        assert st == State("anchor", "tavern", "spawn")
        assert reg.covers("局内.*", st)

    def test_unknown_layer(self):
        scenes = copy.deepcopy(SCENES)
        scenes["palace"]["layer"] = "nowhere"
        with pytest.raises(EntityRegistryError, match="palace"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_out_of_closure_scene_by_id(self):
        reg = EntityRegistry.from_cfg(make_cfg(drop=("palace",)))
        with pytest.raises(SceneUnavailableError, match="不在当前配置闭包.*war3.jiubing2.scenes.palace"):
            reg.parse_state("palace.menethil_waygate")
        with pytest.raises(EntityRegistryError, match="未知区域.*extends") as ei:
            reg.parse_state("皇宫.米奈希尔传送圈")
        assert not isinstance(ei.value, SceneUnavailableError)

    def test_layer_scene_name_conflict(self):
        scenes = copy.deepcopy(SCENES)
        scenes["palace"]["name"] = "局内"
        with pytest.raises(EntityRegistryError, match="命名冲突"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_anchor_conflict(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["anchors"]["forest_entrance"]["aliases"] = ["复活石"]
        with pytest.raises(EntityRegistryError, match="复活石"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_anchor_name_with_dot(self):
        scenes = copy.deepcopy(SCENES)
        scenes["forest_city"]["anchors"]["fishing_spot"]["name"] = "鱼点.北"
        with pytest.raises(EntityRegistryError) as ei:
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        assert "fishing_spot" in str(ei.value) and "'.'" in str(ei.value)

    def test_reserved_wildcard(self):
        scenes = copy.deepcopy(SCENES)
        scenes["palace"]["aliases"] = ["*"]
        with pytest.raises(EntityRegistryError, match="非法字符"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_bad_scene_id(self):
        scenes = copy.deepcopy(SCENES)
        scenes["Palace"] = scenes.pop("palace")
        with pytest.raises(EntityRegistryError, match="非法"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_scene_alias(self):
        scenes = copy.deepcopy(SCENES)
        scenes["forest_city"]["aliases"] = ["旧名"]
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        assert reg.parse_state("旧名.狄安娜") == reg.parse_state("森之城.狄安娜")

    def test_missing_scene_decl(self):
        scenes = copy.deepcopy(SCENES)
        del scenes["palace"]["name"]
        with pytest.raises(EntityRegistryError, match="显示名"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))


# ── 状态解析与范围包含 ───────────────────────────────────


class TestStates:
    def test_id_and_display_equal(self, reg):
        a, b = reg.parse_state("forest_city.diana"), reg.parse_state("森之城.狄安娜")
        assert a == b and hash(a) == hash(b)
        assert reg.display(a) == reg.display(b) == "森之城.狄安娜"
        assert str(a) == "forest_city.diana"

    def test_region_and_bare_forms(self, reg):
        assert str(reg.parse_state("局内.*")) == "ingame.*"
        assert reg.display("forest_city.*") == "森之城.*"
        assert reg.display("kk_room") == "KK房间"

    def test_anchor_not_in_scene(self, reg):
        with pytest.raises(EntityRegistryError, match="守卫队长.*森之城"):
            reg.parse_state("森之城.守卫队长")

    def test_scene_alone(self, reg):
        with pytest.raises(EntityRegistryError, match=r"森之城\.\*.*森之城\.<锚点>"):
            reg.parse_state("森之城")

    def test_too_many_segments(self, reg):
        with pytest.raises(EntityRegistryError, match="两段"):
            reg.parse_state("局内.森之城.狄安娜")

    @pytest.mark.parametrize(
        "req, prov, expected",
        [
            ("局内.*", "森之城.鱼点", True),
            ("局内.*", "森之城.*", True),
            ("森之城.*", "局内.*", False),
            ("森之城.狄安娜", "森之城.*", False),
            ("局内.*", "KK房间", False),
            ("森之城.狄安娜", "forest_city.diana", True),
            ("森之城.狄安娜", "森之城.鱼点", False),
            ("森之城.*", "森之城.狄安娜", True),
            ("森之城.*", "米奈希尔.复活石", False),
            ("KK房间", "KK房间", True),
            ("KK房间", "局内.*", False),
            ("局内.*", "局内.*", True),
        ],
    )
    def test_covers(self, reg, req, prov, expected):
        assert reg.covers(req, prov) is expected


# ── 路线 ─────────────────────────────────────────────────


def _scenes_with_route(sid, rid, route):
    scenes = copy.deepcopy(SCENES)
    scenes[sid].setdefault("edges", {}).setdefault("routes", {})[rid] = route
    return scenes


class TestRoutes:
    def test_fishing_route(self, reg):
        r = reg.route("forest_city.diana_to_fishing_spot")
        assert reg.display(r.from_) == "森之城.狄安娜" and reg.display(r.to) == "森之城.鱼点"
        assert (r.time, r.walk_mode) == (15, 2)

    def test_default_point_from_anchor(self, reg):
        """无 points：用 to 锚点（npc 引用锚点）的接近数据合成走点，walk_mode/time 取路线级。"""
        r = reg.route("forest_city.menethil_waygate_to_diana")
        assert str(r.from_) == "forest_city.menethil_waygate" and str(r.to) == "forest_city.diana"
        assert len(r.points) == 1 and r.points[0].kind == "walk"
        d = r.points[0].data
        assert d["mini_coords"] == [230, 986] and d["coords"] == [936, 532]  # coords + walk_offset
        assert (d["walk_mode"], d["time"]) == (2, 5)
        assert r.points[0].source == "war3.jiubing2.scenes.forest_city.anchors.diana"

    def test_default_point_pure_anchor(self, reg):
        """纯位置锚点自带接近数据，无 points 路线同样可直走。"""
        scenes = _scenes_with_route(
            "forest_city",
            "to_spot",
            {"from": "forest_city.diana", "to": "forest_city.fishing_spot", "time": 9, "walk_mode": 0},
        )
        r = EntityRegistry.from_cfg(make_cfg(scenes=scenes)).route("forest_city.to_spot")
        assert r.points[0].data == {"mini_coords": [138, 961], "coords": [945, 462], "walk_mode": 0, "time": 9}
        assert r.points[0].source == "war3.jiubing2.scenes.forest_city.anchors.fishing_spot"

    def test_default_point_anchor_without_coords(self):
        scenes = copy.deepcopy(SCENES)
        scenes["palace"]["edges"]["routes"] = {
            "nowhere": {"from": "palace.menethil_waygate", "to": "palace.menethil_waygate", "time": 3, "walk_mode": 2}
        }
        with pytest.raises(EntityRegistryError, match="缺少接近坐标"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_teleport_and_npc_points(self):
        """同场景路线可含 teleport / npc 点：walk_mode/time 是边属性，取路线级值。"""
        scenes = copy.deepcopy(SCENES)
        scenes["forest_city"]["edges"]["routes"]["demo"] = {
            "from": "forest_city.fishing_spot",
            "to": "forest_city.menethil_waygate",
            "time": 6,
            "walk_mode": 0,
            "points": [{"npc": "forest_city.diana"}, {"teleport": "forest_city.menethil_waygate"}],
        }
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        npc, tp = reg.route("forest_city.demo").points
        assert npc.kind == "walk" and npc.data["coords"] == [936, 532]
        assert (npc.data["mini_coords"], npc.data["walk_mode"], npc.data["time"]) == ([230, 986], 0, 6)
        assert tp.kind == "teleport" and tp.data["trigger"] == "walk"
        assert tp.data["coords"] == [1326, 280]  # 圈位置从同键锚点合并
        assert tp.source == "war3.jiubing2.scenes.forest_city.edges.teleport.menethil_waygate"

    def test_npc_without_offset(self):
        scenes = copy.deepcopy(SCENES)
        del scenes["forest_city"]["anchors"]["diana"]["walk_offset"]
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        assert reg.route("forest_city.menethil_waygate_to_diana").points[0].data["coords"] == [936, 432]

    def test_from_not_in_scene(self):
        scenes = _scenes_with_route(
            "forest_city",
            "bad",
            {"from": "menethil.resurrection_stone", "to": "forest_city.diana", "time": 1, "walk_mode": 2},
        )
        with pytest.raises(EntityRegistryError, match="应声明在 menethil"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_from_region_must_be_own_scene(self):
        """from 可为 <本场景>.*（任意位置→锚点的接近走段）；其他场景/层级的区域起点不允许。"""
        scenes = _scenes_with_route(
            "forest_city", "ok", {"from": "forest_city.*", "to": "forest_city.diana", "time": 1, "walk_mode": 2}
        )
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        assert str(reg.route("forest_city.ok").from_) == "forest_city.*"
        scenes = _scenes_with_route(
            "forest_city", "bad", {"from": "ingame.*", "to": "forest_city.diana", "time": 1, "walk_mode": 2}
        )
        with pytest.raises(EntityRegistryError, match="须为场景 forest_city"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_to_must_be_anchor(self):
        scenes = _scenes_with_route(
            "forest_city", "bad", {"from": "forest_city.diana", "to": "forest_city.*", "time": 1, "walk_mode": 2}
        )
        with pytest.raises(EntityRegistryError, match="具体锚点"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_to_must_be_same_scene(self):
        """跨场景 to 直接报错（废止胖路线），无论目标场景是否在闭包内。"""
        scenes = _scenes_with_route(
            "menethil",
            "bad",
            {"from": "menethil.forest_entrance", "to": "forest_city.diana", "time": 1, "walk_mode": 2},
        )
        with pytest.raises(EntityRegistryError, match="须为场景 menethil 内的具体锚点"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_route_level_fields_required(self):
        for drop_field in ("time", "walk_mode"):
            scenes = copy.deepcopy(SCENES)
            del scenes["forest_city"]["edges"]["routes"]["diana_to_fishing_spot"][drop_field]
            with pytest.raises(EntityRegistryError, match=drop_field):
                EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def _with_points(self, scenes, points):
        scenes["forest_city"]["edges"]["routes"]["diana_to_fishing_spot"]["points"] = points
        return scenes

    def test_walk_point_missing_field(self):
        scenes = self._with_points(copy.deepcopy(SCENES), [{"coords": [945, 462]}])
        with pytest.raises(EntityRegistryError) as ei:
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        msg = str(ei.value)
        assert "forest_city.diana_to_fishing_spot" in msg and "points[0]" in msg and "mini_coords" in msg

    def test_walk_point_overrides_route_fields(self):
        scenes = self._with_points(
            copy.deepcopy(SCENES), [{"mini_coords": [1, 2], "coords": [3, 4], "walk_mode": 0, "time": 9}]
        )
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        d = reg.route("forest_city.diana_to_fishing_spot").points[0].data
        assert (d["walk_mode"], d["time"]) == (0, 9)

    def test_ambiguous_point(self):
        scenes = self._with_points(
            copy.deepcopy(SCENES), [{"mini_coords": [1, 2], "coords": [3, 4], "npc": "forest_city.diana"}]
        )
        with pytest.raises(EntityRegistryError, match="点类型不明确"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_teleport_missing(self):
        scenes = _scenes_with_route(
            "menethil",
            "bad",
            {
                "from": "menethil.resurrection_stone",
                "to": "menethil.forest_waygate",
                "time": 1,
                "walk_mode": 2,
                "points": [{"teleport": "menethil.no_such_gate"}],
            },
        )
        with pytest.raises(EntityRegistryError) as ei:
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        assert "menethil.bad" in str(ei.value) and "points[0]" in str(ei.value)

    def test_teleport_entry_missing_trigger(self):
        scenes = copy.deepcopy(SCENES)
        del scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["trigger"]
        scenes["menethil"]["edges"].setdefault("routes", {})["demo"] = {
            "from": "menethil.resurrection_stone",
            "to": "menethil.forest_waygate",
            "time": 1,
            "walk_mode": 2,
            "points": [{"teleport": "menethil.forest_waygate"}],
        }
        with pytest.raises(EntityRegistryError, match="trigger"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_npc_missing(self):
        scenes = _scenes_with_route(
            "forest_city",
            "bad",
            {
                "from": "forest_city.menethil_waygate",
                "to": "forest_city.diana",
                "time": 1,
                "walk_mode": 2,
                "points": [{"npc": "forest_city.nobody"}],
            },
        )
        with pytest.raises(EntityRegistryError, match="points\\[0\\]"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_routes_from(self, reg):
        assert {r.ref for r in reg.routes_from("forest_city.menethil_waygate")} == {
            "forest_city.menethil_waygate_to_diana"
        }
        assert {r.ref for r in reg.routes_from("森之城.狄安娜")} == {"forest_city.diana_to_fishing_spot"}
        # 区域起点路线（menethil.* → 复活石）从场景内任意锚点可用
        assert {r.ref for r in reg.routes_from("米奈希尔.复活石")} == {"menethil.resurrection_stone"}

    def test_unknown_route(self, reg):
        with pytest.raises(EntityRegistryError, match="未知路线"):
            reg.route("forest_city.nowhere")

    def test_region_from_route(self, reg):
        """from=<场景>.* 的路线是"任意位置→锚点"接近走段，从场景内任一锚点可用。"""
        r = reg.route("menethil.resurrection_stone")
        assert r.from_.kind == "region" and str(r.to) == "menethil.resurrection_stone"
        assert r.points[0].data["coords"] == [687, 506]
        assert "menethil.resurrection_stone" in {x.ref for x in reg.routes_from("menethil.forest_entrance")}

    def test_session_edges(self):
        """层间会话边：进/退游戏单向边（裸层级/区域/锚点均可端点）。"""
        edges = {
            "session": {
                "enter_game": {"from": "kk_room", "to": "tavern.spawn", "time": 60},
                "leave_game": {"from": "ingame.*", "to": "kk_room", "time": 5},
            }
        }
        reg = EntityRegistry.from_cfg(make_cfg(edges=edges))
        enter, leave = reg.session_edges["enter_game"], reg.session_edges["leave_game"]
        assert (str(enter["from"]), str(enter["to"]), enter["time"]) == ("kk_room", "tavern.spawn", 60)
        assert (str(leave["from"]), str(leave["to"])) == ("ingame.*", "kk_room")

    def test_session_edge_bad_ref(self):
        """闭包外/不存在的场景引用：from_cfg 标记不可用（延迟校验），strict 全量报错。"""
        edges = {"session": {"bad": {"from": "kk_room", "to": "nowhere.x", "time": 1}}}
        reg = EntityRegistry.from_cfg(make_cfg(edges=edges))
        assert reg.session_edges["bad"]["to"] is None and reg.session_edges["bad"]["unavailable"]
        with pytest.raises(EntityRegistryError, match="不存在"):
            EntityRegistry(make_cfg(edges=edges), strict=True)

    def test_variant_field_override(self):
        """变体只覆盖 points（模拟 _deep_merge 合并后结果），from/to 与其他路线不变。"""
        scenes = copy.deepcopy(SCENES)
        new_points = [{"mini_coords": [1, 2], "coords": [3, 4], "walk_mode": 0, "time": 9}]
        scenes["forest_city"]["edges"]["routes"]["diana_to_fishing_spot"]["points"] = new_points
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        r = reg.route("forest_city.diana_to_fishing_spot")
        assert r.points[0].data == new_points[0]
        assert str(r.from_) == "forest_city.diana" and str(r.to) == "forest_city.fishing_spot"


class TestNavigationGraph:
    def _registry_with_forest_route(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["routes"]["forest_entrance_to_forest_waygate"] = {
            "from": "menethil.forest_entrance",
            "to": "menethil.forest_waygate",
            "time": 2,
            "walk_mode": 2,
        }
        return EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_navigation_edges_built_from_item_route_and_teleport(self):
        reg = self._registry_with_forest_route()
        edges = {(e.kind, e.ref): e for e in reg.navigation_edges}
        assert ("item", "forest_entrance_scroll") in edges
        assert ("route", "menethil.forest_entrance_to_forest_waygate") in edges
        assert ("teleport", "menethil.forest_waygate") in edges
        item_edge = edges[("item", "forest_entrance_scroll")]
        assert str(item_edge.from_) == "ingame.*" and str(item_edge.to) == "menethil.forest_entrance"

    def test_find_path_to_region(self):
        reg = self._registry_with_forest_route()
        path = reg.find_path("blackstone_city.*", "forest_city.*", allowed_items={"forest_entrance_scroll"})
        assert [(e.kind, e.ref) for e in path.edges] == [
            ("item", "forest_entrance_scroll"),
            ("route", "menethil.forest_entrance_to_forest_waygate"),
            ("teleport", "menethil.forest_waygate"),
        ]
        assert path.time == 8  # 传送卷 delay 4 + 路线 2 + 踩圈传送 2

    def test_find_path_to_fishing_spot(self):
        reg = self._registry_with_forest_route()
        path = reg.find_path("ingame.*", "forest_city.fishing_spot", allowed_items={"forest_entrance_scroll"})
        assert [(e.kind, e.ref) for e in path.edges] == [
            ("item", "forest_entrance_scroll"),
            ("route", "menethil.forest_entrance_to_forest_waygate"),
            ("teleport", "menethil.forest_waygate"),
            ("route", "forest_city.menethil_waygate_to_diana"),
            ("route", "forest_city.diana_to_fishing_spot"),
        ]

    def test_find_path_filters_unavailable_items(self):
        reg = self._registry_with_forest_route()
        with pytest.raises(EntityRegistryError, match="无法从"):
            reg.find_path("ingame.*", "forest_city.*", allowed_items=set())
        with pytest.raises(EntityRegistryError, match="无法从"):
            reg.find_path("ingame.*", "forest_city.*", allowed_items={"menethil_scroll"})

    def test_find_path_already_in_destination_region(self, reg):
        path = reg.find_path("forest_city.diana", "forest_city.*")
        assert path.edges == () and path.time == 0

    def test_find_path_routes_are_directional(self, reg):
        """路线 points 是单向执行序列；不能隐式反走 diana → menethil_waygate。"""
        with pytest.raises(EntityRegistryError, match="无法从"):
            reg.find_path("forest_city.diana", "forest_city.menethil_waygate", allowed_items=set())

    def _bidi_cfg(self, route):
        scenes = copy.deepcopy(SCENES)
        scenes["forest_city"]["edges"]["routes"]["menethil_waygate_to_diana"] = route
        return make_cfg(scenes=scenes)

    def test_bidirectional_route_expands_reverse(self):
        reg = EntityRegistry.from_cfg(
            self._bidi_cfg(
                {
                    "from": "forest_city.menethil_waygate",
                    "to": "forest_city.diana",
                    "bidirectional": True,
                    "time": 5,
                    "walk_mode": 2,
                }
            )
        )
        rev = reg.movement_fact("forest_city.diana_to_menethil_waygate")
        assert str(rev.from_) == "forest_city.diana"
        assert str(rev.to) == "forest_city.menethil_waygate"
        assert rev.time == 5 and rev.walk_mode == 2
        # 反向边可直接参与寻路
        path = reg.find_path("forest_city.diana", "forest_city.menethil_waygate", allowed_items=set())
        assert any(getattr(e, "ref", None) == "forest_city.diana_to_menethil_waygate" for e in path.edges)

    def test_bidirectional_reverse_overrides(self):
        reg = EntityRegistry.from_cfg(
            self._bidi_cfg(
                {
                    "from": "forest_city.menethil_waygate",
                    "to": "forest_city.diana",
                    "bidirectional": True,
                    "time": 5,
                    "walk_mode": 2,
                    "to_offset": [10, 0],
                    "reverse_time": 8,
                    "reverse_walk_mode": 1,
                    "reverse_to_offset": [-20, 0],
                }
            )
        )
        rev = reg.movement_fact("forest_city.diana_to_menethil_waygate")
        assert rev.time == 8 and rev.walk_mode == 1
        # reverse_to_offset 生效：到达 menethil_waygate（coords [1326, 280]）加 x-20
        assert rev.points[-1].data["coords"] == [1306, 280]
        # 正向 to_offset 不外泄到反向边以外的方向：正向到达 diana 用 to_offset
        fwd = reg.movement_fact("forest_city.menethil_waygate_to_diana")
        assert fwd.points[-1].data["coords"] == [946, 432]

    def test_bidirectional_forward_offset_not_carried_to_reverse(self):
        reg = EntityRegistry.from_cfg(
            self._bidi_cfg(
                {
                    "from": "forest_city.menethil_waygate",
                    "to": "forest_city.diana",
                    "bidirectional": True,
                    "time": 5,
                    "walk_mode": 2,
                    "to_offset": [10, 0],
                }
            )
        )
        rev = reg.movement_fact("forest_city.diana_to_menethil_waygate")
        # 无 reverse_to_offset 时回落锚点本身坐标（menethil_waygate 无 walk_offset）
        assert rev.points[-1].data["coords"] == [1326, 280]

    def test_bidirectional_region_from_rejected(self):
        with pytest.raises(EntityRegistryError, match="区域起点"):
            EntityRegistry.from_cfg(
                self._bidi_cfg(
                    {
                        "from": "forest_city.*",
                        "to": "forest_city.diana",
                        "bidirectional": True,
                        "time": 5,
                        "walk_mode": 2,
                    }
                )
            )

    def test_bidirectional_explicit_points_rejected(self):
        with pytest.raises(EntityRegistryError, match="points"):
            EntityRegistry.from_cfg(
                self._bidi_cfg(
                    {
                        "from": "forest_city.menethil_waygate",
                        "to": "forest_city.diana",
                        "bidirectional": True,
                        "time": 5,
                        "walk_mode": 2,
                        "points": [{"anchor": "forest_city.diana"}],
                    }
                )
            )

    def test_bidirectional_collision_with_explicit_reverse_rejected(self):
        scenes = copy.deepcopy(SCENES)
        scenes["forest_city"]["edges"]["routes"]["menethil_waygate_to_diana"] = {
            "from": "forest_city.menethil_waygate",
            "to": "forest_city.diana",
            "bidirectional": True,
            "time": 5,
            "walk_mode": 2,
        }
        scenes["forest_city"]["edges"]["routes"]["diana_to_menethil_waygate"] = {
            "from": "forest_city.diana",
            "to": "forest_city.menethil_waygate",
            "time": 6,
            "walk_mode": 2,
        }
        with pytest.raises(EntityRegistryError, match="只能留其一"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_find_path_tie_prefers_fewer_edges(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["routes"]["forest_entrance_to_forest_waygate"] = {
            "from": "menethil.forest_entrance",
            "to": "menethil.forest_waygate",
            "time": 2,
            "walk_mode": 2,
        }
        scenes["forest_city"]["edges"]["routes"]["direct_fishing_spot"] = {
            "from": "forest_city.menethil_waygate",
            "to": "forest_city.fishing_spot",
            "time": 20,
            "walk_mode": 2,
        }
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        path = reg.find_path("ingame.*", "forest_city.fishing_spot", allowed_items={"forest_entrance_scroll"})
        assert [(e.kind, e.ref) for e in path.edges][-1] == ("route", "forest_city.direct_fishing_spot")

    def test_teleport_without_to_is_not_navigation_edge(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["teleport"]["resurrection_stone"] = {
            "trigger": "click",
            "walk_mode": 2,
            "time": 3,
            "reach": "ingame.*",
        }
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        assert ("teleport", "menethil.resurrection_stone") not in {(e.kind, e.ref) for e in reg.navigation_edges}


class TestAnchorsAndTeleportEdges:
    def test_entity_anchor(self, reg):
        """锚点即实体记录：位置（name/desc/接近坐标）与交互字段同在一条目。"""
        assert reg.parse_state("森之城.狄安娜") == State("anchor", "forest_city", "diana")
        a = reg.anchor("forest_city.diana")
        assert (a.name, a.desc) == ("狄安娜", "月之女祭司狄安娜")
        assert a.coords == (936, 432) and a.walk_offset == (0, 100)
        s = reg.anchor("blackstone_city.stigmata")
        assert (s.name, s.desc) == ("圣痕", "圣痕npc")
        assert (s.mini_coords, s.coords) == ((209, 887), (1096, 339))

    def test_same_key_teleport_anchor(self, reg):
        """锚点与同键 teleport 条目关联（圈即锚点）；未写 name 时沿用条目 desc。"""
        assert reg.parse_state("menethil.forest_waygate") == State("anchor", "menethil", "forest_waygate")
        assert reg.parse_state("米奈希尔.远古森林外围入口（传送圈）") == State("anchor", "menethil", "forest_waygate")
        assert reg.parse_state("米奈希尔.皇宫传送圈") == State("anchor", "menethil", "palace_waygate")
        a = reg.anchor("forest_city.menethil_waygate")
        assert a.name == "森之城传送圈" and a.coords == (1326, 280)

    def test_coords_inconsistent_with_entry(self):
        """锚点与同键 teleport 条目都写接近坐标且不一致时构建报错（防双写漂移）。"""
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["coords"] = [1, 2]
        with pytest.raises(EntityRegistryError, match="不一致"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_pure_anchor_requires_name(self):
        scenes = copy.deepcopy(SCENES)
        scenes["palace"]["anchors"]["gate"] = {}
        with pytest.raises(EntityRegistryError, match="显示名"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_undeclared_not_anchor(self):
        """teleport 条目未在 anchors 列出时不是锚点（边仍在）。"""
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["teleport"]["orphan_gate"] = {
            "trigger": "walk",
            "mini_coords": [1, 1],
            "coords": [2, 2],
            "walk_mode": 2,
            "time": 1,
        }
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        with pytest.raises(EntityRegistryError, match="orphan_gate"):
            reg.parse_state("menethil.orphan_gate")
        assert "orphan_gate" in reg.teleports("menethil")  # 传送边本身不受影响

    def test_click_teleport_approach_anchor(self):
        """click 传送边可声明同场景接近锚点；执行视图同时携带接近点与右键目标。"""
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["anchors"]["portal_nearby"] = {
            "name": "传送门附近",
            "mini_coords": [10, 10],
            "coords": [100, 100],
        }
        scenes["menethil"]["anchors"]["portal"] = {
            "name": "传送门",
            "mini_coords": [20, 20],
            "coords": [200, 200],
        }
        scenes["menethil"]["edges"]["teleport"]["portal"] = {
            "trigger": "click",
            "walk_mode": 2,
            "time": 2,
            "approach_anchor": "menethil.portal_nearby",
            "to": "palace.menethil_waygate",
        }
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        point = reg.teleport_point("menethil.portal")
        assert point["approach_mini_coords"] == [10, 10]
        assert point["approach_coords"] == [100, 100]
        assert point["coords"] == [200, 200]  # 右键目标仍是传送门本体

    def test_click_teleport_approach_must_be_own_scene_anchor(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["trigger"] = "click"
        scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["approach_anchor"] = "forest_city.diana"
        with pytest.raises(EntityRegistryError, match="须为场景 menethil 内的具体锚点"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_click_teleport_approach_requires_coords(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["anchors"]["portal_nearby"] = {"name": "传送门附近"}
        scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["trigger"] = "click"
        scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["approach_anchor"] = "menethil.portal_nearby"
        with pytest.raises(EntityRegistryError, match="缺少字段"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_teleport_to(self, reg):
        assert reg.teleport_to("menethil.forest_waygate") == State("anchor", "forest_city", "menethil_waygate")
        assert reg.teleport_to("forest_city.menethil_waygate") == State("anchor", "menethil", "forest_waygate")
        assert reg.teleport_to("menethil.palace_waygate") == State("anchor", "palace", "menethil_waygate")

    def test_teleport_to_not_anchor(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["to"] = "forest_city.*"
        with pytest.raises(EntityRegistryError, match="须为具体位置"):
            EntityRegistry.from_cfg(make_cfg(scenes=scenes))

    def test_teleport_to_out_of_closure_deferred(self):
        scenes = {k: SCENES[k] for k in ("menethil", "palace")}
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        assert reg.teleport_to("menethil.palace_waygate") == State("anchor", "palace", "menethil_waygate")
        with pytest.raises(SceneUnavailableError, match="forest_city"):
            reg.teleport_to("menethil.forest_waygate")

    def test_teleport_to_strict_bad_scene(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["to"] = "nowhere.x"
        EntityRegistry.from_cfg(make_cfg(scenes=scenes))  # 非严格：延迟
        with pytest.raises(EntityRegistryError, match="nowhere"):
            EntityRegistry(make_cfg(scenes=scenes), strict=True)


class TestClosureDeferral:
    def test_closure_deferred_route_point(self):
        """路线点引用闭包外实体：构建成功标 unavailable，查询时报错。"""
        scenes = copy.deepcopy({k: SCENES[k] for k in ("menethil", "palace")})
        scenes["menethil"]["edges"]["routes"] = {
            "demo": {
                "from": "menethil.resurrection_stone",
                "to": "menethil.forest_entrance",
                "time": 1,
                "walk_mode": 2,
                "points": [{"npc": "forest_city.diana"}],
            }
        }
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        with pytest.raises(SceneUnavailableError, match="不在当前配置闭包"):
            reg.route("menethil.demo")
        assert "menethil.demo" not in [r.ref for r in reg.routes_from("米奈希尔.复活石")]

    def test_route_in_missing_scene(self):
        reg = EntityRegistry.from_cfg(make_cfg(scenes={k: SCENES[k] for k in ("menethil", "palace")}))
        with pytest.raises(SceneUnavailableError, match="war3.jiubing2.scenes.forest_city"):
            reg.route("forest_city.diana_to_fishing_spot")

    def test_strict_unknown_scene(self):
        scenes = copy.deepcopy(SCENES)
        scenes["menethil"]["edges"]["routes"] = {
            "bad": {"from": "menethil.forest_entrance", "to": "forest_citty.diana", "time": 1, "walk_mode": 2}
        }
        EntityRegistry.from_cfg(make_cfg(scenes=scenes))  # 非严格：延迟
        with pytest.raises(EntityRegistryError) as ei:
            EntityRegistry(make_cfg(scenes=scenes), strict=True)
        assert "menethil.bad" in str(ei.value) and "forest_citty" in str(ei.value)


# ── 占位 ─────────────────────────────────────────────────


class TestTodos:
    def test_route_point_todo(self):
        scenes = copy.deepcopy(SCENES)
        scenes["forest_city"]["edges"]["routes"]["diana_to_fishing_spot"]["points"] = [
            {"mini_coords": [1, 2], "coords": [3, 4], "todo": True}
        ]
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        r = reg.route("forest_city.diana_to_fishing_spot")
        assert "todo" not in r.points[0].data
        assert reg.route_todos("forest_city.diana_to_fishing_spot") == [
            TodoEntry("war3.jiubing2.scenes.forest_city.edges.routes.diana_to_fishing_spot.points[0]", None)
        ]

    def test_route_todos_include_referenced_entries(self):
        """路线占位数 = 路线自身 + 各点 + 被引用的传送/NPC 条目；无 points 路线含锚点源条目。"""
        scenes = copy.deepcopy(SCENES)
        scenes["forest_city"]["anchors"]["diana"]["todo"] = ["coords"]
        scenes["menethil"]["edges"]["teleport"]["forest_waygate"]["todo"] = ["time"]
        scenes["menethil"]["edges"]["routes"] = {
            "demo": {
                "from": "menethil.resurrection_stone",
                "to": "menethil.forest_waygate",
                "time": 1,
                "walk_mode": 2,
                "points": [{"teleport": "menethil.forest_waygate"}],
            }
        }
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes))
        assert reg.route_todos("forest_city.menethil_waygate_to_diana") == [
            TodoEntry("war3.jiubing2.scenes.forest_city.anchors.diana", ("coords",))
        ]
        assert reg.route_todos("menethil.demo") == [
            TodoEntry("war3.jiubing2.scenes.menethil.edges.teleport.forest_waygate", ("time",))
        ]

    def test_no_todos(self, reg):
        assert reg.route_todos("forest_city.diana_to_fishing_spot") == []


class TestUserNavigationRoutes:
    USER_ROUTE = {
        "id": "forest_city.custom_fishing",
        "type": "navigation",
        "content": {
            "from": "forest_city.diana",
            "to": "forest_city.fishing_spot",
            "time": 3,
            "walk_mode": 2,
        },
    }

    def test_user_route_merged_transparently(self):
        """4.3：显式注入用户导航路线后，route/routes_from 查询与系统路线一致。"""
        cfg = make_cfg()
        reg = EntityRegistry.from_cfg(cfg, user_routes=[self.USER_ROUTE])
        route = reg.route("forest_city.custom_fishing")
        assert route.time == 3 and str(route.to) == "forest_city.fishing_spot"
        assert "forest_city.custom_fishing" in {r.ref for r in reg.routes_from("forest_city.diana")}
        # 构建注册表不污染原配置闭包
        assert "custom_fishing" not in cfg["war3"]["jiubing2"]["scenes"]["forest_city"]["edges"]["routes"]

    def test_user_route_from_cfg_metadata(self):
        """4.3：配置管线传入的 _user_navigation_routes 元数据在 EntityRegistry 构建时合并。"""
        cfg = make_cfg()
        cfg["war3"]["jiubing2"]["_user_navigation_routes"] = [
            {"id": self.USER_ROUTE["id"], "content": self.USER_ROUTE["content"]}
        ]
        reg = EntityRegistry.from_cfg(cfg)
        assert reg.route("forest_city.custom_fishing").walk_mode == 2

    def test_user_route_missing_scene_stays_invisible(self):
        """闭包外场景不补造残缺声明；与系统场景闭包可见性一致。"""
        scenes = {k: SCENES[k] for k in ("menethil", "palace")}
        reg = EntityRegistry.from_cfg(make_cfg(scenes=scenes), user_routes=[self.USER_ROUTE])
        with pytest.raises(SceneUnavailableError):
            reg.route("forest_city.custom_fishing")

    def test_user_route_conflict_with_system_rejected(self):
        bad = dict(self.USER_ROUTE)
        bad["id"] = "forest_city.menethil_waygate_to_diana"
        with pytest.raises(EntityRegistryError, match="撞 id"):
            EntityRegistry.from_cfg(make_cfg(), user_routes=[bad])


class TestWorkTracks:
    CONTENT = {
        "type": "execution",
        "name": "测试作业",
        "scene": "forest_city",
        "purpose": "atomic",
        "points": [
            {
                "desc": "狄安娜附近",
                "anchor": "forest_city.diana",
                "offset": [0, 100],
                "walk_mode": 0,
                "time": 5,
            }
        ],
    }

    def test_pure_data_module_imports_no_dm_or_pywin32(self):
        code = (
            "import sys; "
            "import GameBot.runner.business.war3.jiubing2.entity_registry; "
            "print(any(n == 'dm' or n.startswith('dm.') or n == 'win32com' or n.startswith('win32com.') for n in sys.modules))"
        )
        result = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True, text=True)
        assert result.stdout.strip() == "False"

    def test_scene_routes_are_movement_facts(self, reg):
        fact = reg.movement_fact("forest_city.diana_to_fishing_spot")
        assert fact is reg.route("forest_city.diana_to_fishing_spot")
        assert fact.ref in reg.movement_facts
        assert fact.__class__.__name__ == "MovementFact"

    def test_work_track_points_store_anchor_reference_not_coords(self, reg):
        track = reg.work_track("demo", copy.deepcopy(self.CONTENT))
        assert track.scene == "forest_city" and track.purpose == "atomic"
        point = track.points[0]
        assert str(point.anchor) == "forest_city.diana"
        assert point.offset == (0, 100)
        assert "coords" not in point.data and "mini_coords" not in point.data

    def test_resolve_work_track_points_derives_coords_from_anchor(self, reg):
        points = reg.resolve_work_track_points("demo", copy.deepcopy(self.CONTENT))
        assert points == [
            {
                "desc": "狄安娜附近",
                "walk_mode": 0,
                "time": 5,
                "mini_coords": [230, 986],
                "coords": [936, 532],
            }
        ]

    def test_inline_absolute_coords_rejected(self, reg):
        content = copy.deepcopy(self.CONTENT)
        content["points"][0]["coords"] = [936, 532]
        with pytest.raises(EntityRegistryError, match="内联绝对坐标"):
            reg.work_track("demo", content)

    def test_pure_navigation_purpose_rejected(self, reg):
        content = copy.deepcopy(self.CONTENT)
        content["purpose"] = "stigmata_transfer"
        with pytest.raises(EntityRegistryError, match="纯导航"):
            reg.work_track("demo", content)

    def test_anchor_must_be_in_track_scene(self, reg):
        content = copy.deepcopy(self.CONTENT)
        content["points"][0]["anchor"] = "menethil.resurrection_stone"
        with pytest.raises(EntityRegistryError, match="场景 forest_city 内具体锚点"):
            reg.work_track("demo", content)

    def test_graph_distinguishes_movement_facts_and_work_tracks(self):
        from GameBot.runner.business.war3.jiubing2.route_graph import render_mermaid

        content = copy.deepcopy(self.CONTENT)
        content["points"].append(
            {"desc": "鱼点", "anchor": "forest_city.fishing_spot", "offset": [0, 0], "walk_mode": 1, "time": 3}
        )
        cfg = make_cfg()
        cfg["war3"]["jiubing2"]["_work_tracks"] = {"demo": content}
        reg = EntityRegistry.from_cfg(cfg)
        text = render_mermaid(reg)
        assert "移动事实·" in text
        assert "作业轨迹 demo" in text
        assert "作业轨迹：点位顺序（不用于寻路）" in text
        assert all(not isinstance(edge.payload, type(reg.work_tracks["demo"])) for edge in reg.navigation_edges)


def test_anchor_tags_are_exposed_and_queryable(reg):
    assert reg.anchor("forest_city.fishing_spot").tags == ("fishing_spot",)
    assert reg.position_refs_with_tag("fishing_spot") == ["forest_city.fishing_spot"]
    assert reg.position_has_tag("forest_city.fishing_spot", "fishing_spot")
    assert not reg.position_has_tag("forest_city.diana", "fishing_spot")
    assert not reg.position_has_tag("forest_city.*", "fishing_spot")


def test_anchor_tags_reject_invalid_values():
    cfg = make_cfg()
    cfg["war3"]["jiubing2"]["scenes"]["forest_city"]["anchors"]["fishing_spot"]["tags"] = ["bad-tag"]
    with pytest.raises(EntityRegistryError, match="非法"):
        EntityRegistry.from_cfg(cfg)


def test_anchor_tags_reject_duplicate_values():
    cfg = make_cfg()
    cfg["war3"]["jiubing2"]["scenes"]["forest_city"]["anchors"]["fishing_spot"]["tags"] = [
        "fishing_spot",
        "fishing_spot",
    ]
    with pytest.raises(EntityRegistryError, match="重复"):
        EntityRegistry.from_cfg(cfg)
