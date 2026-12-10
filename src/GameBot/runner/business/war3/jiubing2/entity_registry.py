"""九种兵器2 实体注册表 — 物品、层级、场景、锚点、位置状态与场景路线。

纯数据模块：由已加载的配置闭包（load_task 结果）构建，不导入 dm/pywin32，
不做输入注入也不截图，可直接单元测试。

- ItemTable：只读 war3.jiubing2.items（数字 id + 稳定 key + 显示名 + cd/landing/aliases），
  只需物品 id 的使用方只构建它，不牵连场景/路线校验
- EntityRegistry：组合 ItemTable，再加层级/场景/锚点/路线与物品落点解析

位置状态写法（点分两段，每段接受 id / 显示名 / 别名）：
- 具体位置 `forest_city.diana` / `森之城.狄安娜`
- 区域 `forest_city.*` / `局内.*`
- 无场景层级 `KK房间`

全量校验：`uv run python -m GameBot.runner.business.war3.jiubing2.entity_registry check`
"""

from __future__ import annotations

import copy
import heapq
import re
import sys
from dataclasses import dataclass, field
from typing import Optional, Union

from GameBot.config.system.derive import collect_todos

_ID_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_BAD_NAME_RE = re.compile(r"[.*\s]")
WILDCARD = "*"
_SCENES_PREFIX = "war3.jiubing2.scenes"
_ITEMS_PATH = "war3.jiubing2.items"
# 走点/NPC/锚点接近数据必需字段；time/walk_mode 已上移到路线级（点内可显式覆盖）
_WALK_FIELDS = ("mini_coords", "coords")
_TELEPORT_FIELDS = _WALK_FIELDS + ("walk_mode", "time", "trigger")


class EntityRegistryError(Exception):
    """实体注册表构建或查询错误。"""


class SceneUnavailableError(EntityRegistryError):
    """引用的场景不在当前配置闭包内（可能存在，但当前任务未 extends）。"""

    def __init__(self, scene_id: str, message: str):
        super().__init__(message)
        self.scene_id = scene_id


def scene_anchor_view(scene_cfg: dict, aid: str) -> dict:
    """锚点消费视图：anchors.<aid> 条目 + 指向该锚点的接近路线（from=场景.*）走路参数。

    锚点条目只放位置与交互数据；"场景.* → 锚点"接近走段是一条 from 为区域起点的
    场景内路线（edges.routes，walk_mode/time 在路线上），用于业务导航接近（如复活石
    落地、皇宫入口→无尽NPC）；任务积木内部的接/交走段由任务 route 引用的
    执行路线与 npc_walk_* 表达，不在场景文件重复。
    """
    anchor = (scene_cfg.get("anchors") or {}).get(aid) or {}
    approach: dict = {}
    for entry in ((scene_cfg.get("edges") or {}).get("routes") or {}).values():
        if not isinstance(entry, dict):
            continue
        frm, to = str(entry.get("from") or ""), str(entry.get("to") or "")
        if frm.endswith(".*") and to.endswith(f".{aid}"):
            approach = entry
            break
    view = copy.deepcopy(anchor)
    for k in ("walk_mode", "time"):
        if k in approach:
            view[k] = copy.deepcopy(approach[k])
    return view


# ── 数据模型 ─────────────────────────────────────────────


@dataclass(frozen=True)
class Item:
    id: int
    key: str
    name: str
    cd: float
    landing: Optional[str] = None  # 落点原始文本（解析结果由 EntityRegistry.landing 提供）
    aliases: tuple = ()
    delay: Optional[float] = None  # 施法延迟（物品边耗时：使用到落点，实测值）；None = 未标定
    cd_group: Optional[str] = None  # 共享冷却组；同组任一物品进入冷却时，同组物品都不可用


@dataclass(frozen=True)
class Layer:
    id: str
    name: str
    aliases: tuple = ()


@dataclass(frozen=True)
class Anchor:
    id: str
    name: str
    desc: str = ""
    aliases: tuple = ()
    # 接近数据（"在哪、站哪"）：mini_coords/coords 存在时，指向该锚点的无 points 路线可直走
    mini_coords: Optional[tuple] = None
    coords: Optional[tuple] = None
    walk_offset: Optional[tuple] = None
    tags: tuple = ()  # 语义标签（如 fishing_spot），供能力/目标按类型查询位置


@dataclass(frozen=True)
class Scene:
    id: str
    name: str
    layer: str
    anchors: tuple = ()  # tuple[Anchor, ...]
    aliases: tuple = ()

    def anchor(self, aid: str) -> Optional[Anchor]:
        return next((a for a in self.anchors if a.id == aid), None)


@dataclass(frozen=True)
class State:
    """规范位置状态。kind: anchor（具体位置）/ region（区域）/ bare（无场景层级）。

    str(state) 为 id 形式；显示形式用 EntityRegistry.display(state)。
    """

    kind: str
    area: str
    anchor: Optional[str] = None

    def __str__(self) -> str:
        if self.kind == "anchor":
            return f"{self.area}.{self.anchor}"
        if self.kind == "region":
            return f"{self.area}.{WILDCARD}"
        return self.area


@dataclass(frozen=True)
class RoutePoint:
    """可执行路线点：kind 为 walk（mini_coords/coords/walk_mode/time）或 teleport（传送条目全部字段）。"""

    kind: str
    data: dict = field(compare=False, hash=False)
    source: str = ""


@dataclass(frozen=True)
class MovementFact:
    """场景内步行连接事实（原“导航路线”）。

    它只表达锚点/区域之间有向移动如何发生、代价多少；刷怪、巡逻、采集等
    作业序列不属于本类，见 WorkTrack。
    """

    ref: str
    scene: str
    id: str
    from_: State
    to: Optional[State]  # 同场景锚点；None = 闭包外场景引用延迟中
    time: float  # 路线级耗时（选路代价 + 点缺省等待）
    walk_mode: int  # 路线级走法（点可显式覆盖）
    points: tuple = ()  # tuple[RoutePoint, ...]
    unavailable_reason: Optional[str] = None
    todos: tuple = field(default=(), compare=False)  # tuple[TodoEntry, ...]


# 兼容旧命名：scene edges.routes 过去叫 Route。新代码应使用 MovementFact。
Route = MovementFact


@dataclass(frozen=True)
class WorkTrackPoint:
    """作业轨迹点位：只保存锚点引用与显式偏移，不保存绝对坐标。"""

    anchor: State
    offset: tuple
    data: dict = field(compare=False, hash=False)
    source: str = ""


@dataclass(frozen=True)
class WorkTrack:
    """刷怪、巡逻、采集等作业轨迹。

    作业轨迹不是导航事实，不参与 find_path；点位统一通过锚点解析坐标，
    坐标只允许在锚点上定义。
    """

    id: str
    name: str
    scene: str
    purpose: str
    points: tuple = ()  # tuple[WorkTrackPoint, ...]
    return_anchor: Optional[str] = None
    todos: tuple = field(default=(), compare=False)


@dataclass(frozen=True)
class NavigationEdge:
    """导航图边：item（物品）/ route（场景内路线）/ teleport（传送）。

    payload 分别为 Item / Route / 传送条目原始 dict；边本身只表达拓扑与代价，
    是否可执行在使用侧校验（如物品必须在背包且有快捷键）。
    """

    kind: str
    ref: str
    from_: State
    to: State
    time: float
    payload: object = field(compare=False, hash=False)


@dataclass(frozen=True)
class NavigationPath:
    """一次跨场景导航搜索结果：按顺序执行 edges 可到达 destination 覆盖的位置。"""

    start: State
    destination: State
    edges: tuple = ()  # tuple[NavigationEdge, ...]
    time: float = 0


# ── 通用校验 ─────────────────────────────────────────────


def _check_id(value, what: str) -> str:
    if not isinstance(value, str) or not _ID_RE.match(value):
        raise EntityRegistryError(f"{what} 的 id {value!r} 非法：须为 ASCII 小写下划线（^[a-z][a-z0-9_]*$）")
    return value


def _check_name(value, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise EntityRegistryError(f"{what} 缺少显示名或显示名不是字符串：{value!r}")
    bad = _BAD_NAME_RE.search(value)
    if bad:
        ch = "空白" if bad.group().isspace() else f"'{bad.group()}'"
        raise EntityRegistryError(f"{what} 的名称 '{value}' 含非法字符 {ch}（显示名与别名不得含 . * 空白）")
    return value


def _check_aliases(raw, what: str) -> tuple:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise EntityRegistryError(f"{what} 的 aliases 须为字符串列表，收到 {raw!r}")
    return tuple(_check_name(a, f"{what} 的别名") for a in raw)


def _check_tags(raw, what: str) -> tuple:
    """锚点语义标签校验：ASCII 小写下划线列表，重复标签报错。"""

    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise EntityRegistryError(f"{what} 的 tags 须为字符串列表，收到 {raw!r}")
    tags = tuple(_check_id(tag, f"{what} 的 tag") for tag in raw)
    if len(set(tags)) != len(tags):
        raise EntityRegistryError(f"{what} 的 tags 存在重复项: {raw!r}")
    return tags


def _check_coords(raw, what: str) -> Optional[tuple]:
    """[x, y] 坐标校验；None 直返，否则返回二元组。"""
    if raw is None:
        return None
    if (
        not isinstance(raw, list)
        or len(raw) != 2
        or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in raw)
    ):
        raise EntityRegistryError(f"{what} 须为 [x, y] 两个数，收到 {raw!r}")
    return tuple(raw)


def _edges(scfg: dict, table: str) -> dict:
    """场景配置 edges 子表：scfg["edges"]["teleport"/"routes"]。"""
    return ((scfg.get("edges") or {}).get(table)) or {}


class _NameIndex:
    """命名空间索引：id/显示名/别名 → 实体；同一命名空间内文本冲突即报错。"""

    def __init__(self, space: str):
        self.space = space
        self._map: dict = {}

    def add(self, texts, owner, label: str):
        for t in texts:
            prev = self._map.get(t)
            if prev is not None and prev[0] is not owner:
                raise EntityRegistryError(f"{self.space}命名冲突：'{t}' 同时属于 {prev[1]} 与 {label}")
            self._map[t] = (owner, label)

    def get(self, text):
        hit = self._map.get(text)
        return hit[0] if hit else None


# ── 物品表 ───────────────────────────────────────────────


class ItemTable:
    """物品表：war3.jiubing2.items 的只读索引（不涉及场景/路线）。"""

    def __init__(self, items: list):
        if not items:
            raise EntityRegistryError(f"{_ITEMS_PATH} 缺失或为空")
        self._by_id: dict = {}
        self._raw: dict = {}  # key -> 原始条目（占位查询用）
        self._index = _NameIndex("物品")
        for raw in items:
            item = self._parse_item(raw)
            if item.id in self._by_id:
                raise EntityRegistryError(f"物品 id={item.id} 重复：{self._by_id[item.id].key} 与 {item.key}")
            self._index.add((item.key, item.name, *item.aliases), item, item.key)
            self._by_id[item.id] = item
            self._raw[item.key] = raw

    @classmethod
    def from_cfg(cls, cfg: dict) -> "ItemTable":
        """由配置闭包构建（读 war3.jiubing2.items）。"""
        return cls(cfg.get("war3", {}).get("jiubing2", {}).get("items") or [])

    @staticmethod
    def _parse_item(raw) -> Item:
        if not isinstance(raw, dict):
            raise EntityRegistryError(f"物品条目须为表，收到 {raw!r}")
        what = f"物品(id={raw.get('id')!r}, name={raw.get('name')!r})"
        iid = raw.get("id")
        if not isinstance(iid, int) or isinstance(iid, bool):
            raise EntityRegistryError(f"{what} 缺少整数 id")
        if "key" not in raw:
            raise EntityRegistryError(f"{what} 缺少 key")
        key = _check_id(raw["key"], what)
        name = _check_name(raw.get("name"), what)
        if "cd" not in raw:
            raise EntityRegistryError(f"{what} 缺少 cd（冷却秒数必填，无缺省值）")
        cd = raw["cd"]
        if isinstance(cd, bool) or not isinstance(cd, (int, float)) or cd < 0:
            raise EntityRegistryError(f"{what} 的 cd 须为非负数，收到 {cd!r}")
        landing = raw.get("landing")
        if landing is not None and not isinstance(landing, str):
            raise EntityRegistryError(f"{what} 的 landing 须为位置字符串，收到 {landing!r}")
        delay = raw.get("delay")
        if delay is not None and (isinstance(delay, bool) or not isinstance(delay, (int, float)) or delay < 0):
            raise EntityRegistryError(f"{what} 的 delay 须为非负数，收到 {delay!r}")
        cd_group = raw.get("cd_group")
        if cd_group is not None:
            cd_group = _check_id(cd_group, f"{what} 的 cd_group")
        return Item(iid, key, name, cd, landing, _check_aliases(raw.get("aliases"), what), delay, cd_group)

    def __iter__(self):
        return iter(self._by_id.values())

    def item(self, ref: Union[str, int]) -> Item:
        """按 key / 显示名 / 别名 / 数字 id 查物品；找不到抛 EntityRegistryError。"""
        if isinstance(ref, int) and not isinstance(ref, bool):
            return self.item_by_id(ref)
        hit = self._index.get(ref)
        if hit is None and isinstance(ref, str) and ref.isdigit():
            hit = self._by_id.get(int(ref))
        if hit is None:
            raise EntityRegistryError(f"未知物品引用 '{ref}'（{_ITEMS_PATH} 中无此 key/显示名/别名/id）")
        return hit

    def item_id(self, key: str) -> int:
        """按 key（或显示名/别名）取数字 id。"""
        return self.item(key).id

    def item_by_id(self, item_id: int) -> Item:
        hit = self._by_id.get(item_id)
        if hit is None:
            raise EntityRegistryError(f"未知物品 id={item_id}")
        return hit

    def cooldown_key(self, ref: Union[str, int]) -> str:
        """物品冷却判定键：有 cd_group 用共享组，否则退回物品自身 key。"""
        item = self.item(ref)
        return item.cd_group or item.key

    def shares_cooldown(self, left: Union[str, int], right: Union[str, int]) -> bool:
        """判断两个物品引用是否共享同一冷却。"""
        return self.cooldown_key(left) == self.cooldown_key(right)

    def item_todos(self, ref: Union[str, int]) -> list:
        """物品条目上的占位（路径形如 war3.jiubing2.items[menethil_scroll]）。"""
        key = self.item(ref).key
        return collect_todos(self._raw[key], f"{_ITEMS_PATH}[{key}]")


# ── 实体注册表 ───────────────────────────────────────────


class EntityRegistry:
    """层级/场景/锚点/路线 + 物品表。只读入参 cfg 闭包，不 load_task。

    :param strict: 全量校验模式——引用不到的场景直接报错（而非按"闭包外"延迟）
    """

    def __init__(self, cfg: dict, strict: bool = False, user_routes: Optional[list] = None):
        self._strict = strict
        j2 = cfg.get("war3", {}).get("jiubing2", {})
        self.items = ItemTable(j2.get("items") or [])
        raw_scenes: dict = dict(j2.get("scenes") or {})
        # 用户层导航路线是路线实体，不是 dot-path 补丁。配置加载管线把它们放在
        # _user_navigation_routes 元数据中；这里在构建注册表时合并进场景 routes，
        # 后续 route()/routes_from() 对系统/用户路线透明一致。
        nav_rows = user_routes if user_routes is not None else j2.get("_user_navigation_routes") or []
        self._scenes_cfg: dict = self._merge_user_navigation_routes(raw_scenes, nav_rows)
        self.layers: dict = {}  # id -> Layer
        self.scenes: dict = {}  # id -> Scene
        self._areas = _NameIndex("层级/场景")
        self._anchor_index: dict = {}  # scene id -> _NameIndex
        self.movement_facts: dict = {}  # ref -> MovementFact（scene edges.routes）
        self.routes = self.movement_facts  # 兼容旧查询名；新代码用 movement_facts
        self.work_tracks: dict = {}  # route id -> WorkTrack（不参与导航）
        self.navigation_edges: list = []  # list[NavigationEdge]（物品/步行连接/传送边）
        self.unavailable_navigation_edges: list = []  # 因 todo/缺项不参与自动导航的事实
        self.session_edges: dict = {}  # eid -> {from,to,time,desc,source}（层间会话边，单向）
        self._landings: dict = {}  # item key -> State | SceneUnavailableError

        self._build_layers(j2.get("layers"))
        self._build_scenes()
        self._check_teleport_tos()
        self._build_landings()
        self._build_routes()
        self._build_work_tracks(j2.get("_work_tracks") or {})
        self._build_navigation_edges()
        self._build_session_edges(j2.get("edges"))

    @classmethod
    def from_cfg(cls, cfg: dict, user_routes: Optional[list] = None) -> "EntityRegistry":
        """由任务配置闭包构建；闭包外场景的引用延迟到查询时报错。"""
        return cls(cfg, user_routes=user_routes)

    @classmethod
    def load_all(cls) -> "EntityRegistry":
        """全量校验入口：加载全部 scenes/*.yaml 合并后严格构建（工具/集成测试用）。"""
        from GameBot.config import config

        merged = copy.deepcopy(config.load_task("war3.jiubing2"))
        scenes = merged["war3"]["jiubing2"].setdefault("scenes", {})
        scenes_dir = config.config_dir / "war3" / "jiubing2" / "scenes"
        for path in sorted(scenes_dir.glob("*.yaml")):
            sid = path.stem
            loaded = config.load_task(f"{_SCENES_PREFIX}.{sid}")
            node = loaded.get("war3", {}).get("jiubing2", {}).get("scenes", {}).get(sid)
            if node is not None:
                scenes[sid] = copy.deepcopy(node)
        tracks = {}
        routes_dir = config.config_dir / "war3" / "jiubing2" / "routes"
        for path in sorted(routes_dir.glob("*.yaml")):
            rid = path.stem
            loaded = config.load_task(f"war3.jiubing2.routes.{rid}")
            node = loaded.get("war3", {}).get("jiubing2", {}).get("routes", {}).get(rid)
            if node is not None:
                tracks[rid] = copy.deepcopy(node)
        if tracks:
            merged["war3"]["jiubing2"]["_work_tracks"] = tracks
        return cls(merged, strict=True)

    # ── 构建 ──

    @staticmethod
    def _merge_user_navigation_routes(scenes_cfg: dict, user_routes) -> dict:
        """合并用户层 navigation 路线到场景 routes（不改输入配置闭包）。

        用户路线 id 为 `<场景>.<路线id>`；场景不在当前闭包时保持不可见，
        与系统场景的闭包语义一致。与系统路线撞 id 属于命名完整性破坏，直接报错。
        """
        merged = dict(scenes_cfg)
        for row in user_routes or []:
            if not isinstance(row, dict):
                raise EntityRegistryError(f"用户导航路线条目须为对象，收到 {row!r}")
            if row.get("type", "navigation") != "navigation":
                continue
            route_id = row.get("id")
            if not isinstance(route_id, str) or route_id.count(".") != 1:
                raise EntityRegistryError(f"用户导航路线 id 须为 '<场景>.<路线id>'，实际: {route_id!r}")
            sid, rid = route_id.split(".", 1)
            if sid not in merged:
                continue  # 闭包外场景：不补造残缺场景声明
            content = row.get("content")
            if not isinstance(content, dict):
                raise EntityRegistryError(f"用户导航路线 {route_id} 的 content 须为对象")
            scene = copy.deepcopy(merged[sid])
            edges = scene.setdefault("edges", {})
            routes = edges.setdefault("routes", {})
            if rid in routes:
                raise EntityRegistryError(f"用户导航路线 {route_id} 与系统路线撞 id")
            routes[rid] = copy.deepcopy(content)
            merged[sid] = scene
        return merged

    def _build_layers(self, raw):
        if not isinstance(raw, dict) or not raw:
            raise EntityRegistryError("war3.jiubing2.layers 缺失或为空")
        for lid, lcfg in raw.items():
            what = f"层级 {lid}"
            _check_id(lid, what)
            if not isinstance(lcfg, dict):
                raise EntityRegistryError(f"{what} 须为表")
            if "anchors" in lcfg:
                raise EntityRegistryError(f"{what} 不得挂锚点（锚点只属于场景，如出生点属于 tavern）")
            layer = Layer(lid, _check_name(lcfg.get("name"), what), _check_aliases(lcfg.get("aliases"), what))
            self._areas.add((layer.id, layer.name, *layer.aliases), layer, what)
            self.layers[lid] = layer

    def _build_scenes(self):
        for sid, scfg in self._scenes_cfg.items():
            what = f"场景 {sid}"
            _check_id(sid, what)
            decl = scfg if isinstance(scfg, dict) else None
            if not isinstance(decl, dict):
                raise EntityRegistryError(f"{what} 缺少场景声明（{_SCENES_PREFIX}.{sid}）")
            name = _check_name(decl.get("name"), what)
            layer = decl.get("layer")
            if layer not in self.layers:
                raise EntityRegistryError(f"{what} 的 layer {layer!r} 不是已注册层级（{sorted(self.layers)}）")
            tps = _edges(scfg, "teleport")
            index = _NameIndex(f"场景 {sid} 的锚点")
            anchors = []
            for aid, acfg in (decl.get("anchors") or {}).items():
                awhat = f"场景 {sid} 的锚点 {aid}"
                _check_id(aid, awhat)
                if not isinstance(acfg, dict):
                    raise EntityRegistryError(f'{awhat} 须为表（如 {{name = "显示名"}}）')
                # 同键关联：锚点即该传送圈；显示名、desc、接近数据可继承条目
                entry = tps.get(aid)
                aname = acfg.get("name") or (entry or {}).get("name") or (entry or {}).get("desc")
                desc = acfg.get("desc")
                if desc is None:
                    desc = (entry or {}).get("desc", "")
                fields = {}
                for f in ("mini_coords", "coords", "walk_offset"):
                    av, ev = acfg.get(f), (entry or {}).get(f)
                    if av is not None and ev is not None and av != ev:
                        raise EntityRegistryError(f"{awhat} 的 {f} 与同键 teleport 条目不一致（锚点 {av} / 条目 {ev}）")
                    fields[f] = _check_coords(av if av is not None else ev, f"{awhat} 的 {f}")
                anchor = Anchor(
                    aid,
                    _check_name(aname, awhat),
                    desc or "",
                    _check_aliases(acfg.get("aliases"), awhat),
                    fields["mini_coords"],
                    fields["coords"],
                    fields["walk_offset"],
                    _check_tags(acfg.get("tags"), awhat),
                )
                index.add((anchor.id, anchor.name, *anchor.aliases), anchor, awhat)
                anchors.append(anchor)
            scene = Scene(sid, name, layer, tuple(anchors), _check_aliases(decl.get("aliases"), what))
            self._areas.add((scene.id, scene.name, *scene.aliases), scene, what)
            self._anchor_index[sid] = index
            self.scenes[sid] = scene

    def _build_landings(self):
        for item in self.items:
            if item.landing is None:
                continue
            try:
                st = self.parse_state(item.landing)
            except SceneUnavailableError as e:
                self._landings[item.key] = e
                continue
            except EntityRegistryError as e:
                raise EntityRegistryError(f"物品 {item.key} 的 landing '{item.landing}' 无法解析：{e}") from None
            if st.kind != "anchor":
                raise EntityRegistryError(f"物品 {item.key} 的 landing '{item.landing}' 须为具体位置（<场景>.<锚点>）")
            self._landings[item.key] = st

    def _check_teleport_tos(self):
        """校验 teleport 的 to/reach/approach_anchor；闭包外场景延迟到使用时再报。"""
        for sid, scfg in self._scenes_cfg.items():
            for tid, entry in _edges(scfg, "teleport").items():
                if not isinstance(entry, dict):
                    continue  # 锚点注册已报错

                approach_text = entry.get("approach_anchor")
                if approach_text is not None:
                    if entry.get("trigger") != "click":
                        raise EntityRegistryError(f"传送条目 {sid}.{tid} 的 approach_anchor 仅适用于 trigger: click")
                    try:
                        approach = self.parse_state(approach_text)
                    except EntityRegistryError as e:
                        raise EntityRegistryError(
                            f"传送条目 {sid}.{tid} 的 approach_anchor {approach_text!r} 无法解析：{e}"
                        ) from None
                    if approach.kind != "anchor" or approach.area != sid:
                        raise EntityRegistryError(
                            f"传送条目 {sid}.{tid} 的 approach_anchor {approach_text!r} 须为场景 {sid} 内的具体锚点"
                        )
                    approach_entry = ((scfg.get("anchors") or {}).get(approach.anchor)) or {}
                    missing = [f for f in _WALK_FIELDS if f not in approach_entry]
                    if missing:
                        raise EntityRegistryError(
                            f"传送条目 {sid}.{tid} 的 approach_anchor {approach_text!r} 缺少字段 {missing}"
                        )

                to_text = entry.get("to")
                if to_text is not None:
                    try:
                        st = self.parse_state(to_text)
                    except SceneUnavailableError:
                        st = None  # 目标场景不在闭包：延迟到 teleport_to 使用时报
                    except EntityRegistryError as e:
                        raise EntityRegistryError(f"传送条目 {sid}.{tid} 的 to {to_text!r} 无法解析：{e}") from None
                    if st is not None and st.kind != "anchor":
                        raise EntityRegistryError(
                            f"传送条目 {sid}.{tid} 的 to {to_text!r} 须为具体位置（<场景>.<锚点>）"
                        )

                reach_text = entry.get("reach")
                if reach_text is not None:
                    try:
                        self.parse_state(reach_text)
                    except SceneUnavailableError:
                        pass  # 目标场景不在闭包：延迟到使用时再报
                    except EntityRegistryError as e:
                        raise EntityRegistryError(
                            f"传送条目 {sid}.{tid} 的 reach {reach_text!r} 无法解析：{e}"
                        ) from None

    def _anchor_entry(self, sid: str, aid: str):
        """锚点接近数据的原始定义条目与配置路径（锚点声明优先，同键 edges.teleport 条目兜底）。"""
        scfg = self._scenes_cfg.get(sid) or {}
        acfg = (scfg.get("anchors") or {}).get(aid)
        if isinstance(acfg, dict):
            return acfg, f"{_SCENES_PREFIX}.{sid}.anchors.{aid}"
        entry = _edges(scfg, "teleport").get(aid)
        if isinstance(entry, dict):
            return entry, f"{_SCENES_PREFIX}.{sid}.edges.teleport.{aid}"
        return None, f"{_SCENES_PREFIX}.{sid}.anchors.{aid}"

    def _merge_teleport_approach(self, data: dict, sid: str, entry: dict):
        """把 click 传送边的 approach_anchor 接近坐标合并进执行视图。

        传送锚点本身的 coords 是右键目标；approach_anchor 的 mini_coords/coords
        是触发前先走到的附近位置。后者只用于 click 边，walk 传送圈不使用。
        """
        approach_text = entry.get("approach_anchor")
        if not approach_text:
            return
        approach_state = self.parse_state(approach_text)
        approach = ((self._scenes_cfg[sid].get("anchors") or {}).get(approach_state.anchor)) or {}
        for source, target in (("mini_coords", "approach_mini_coords"), ("coords", "approach_coords")):
            if source in approach:
                data[target] = copy.deepcopy(approach[source])

    def _build_routes(self):
        for sid, scfg in self._scenes_cfg.items():
            scene_routes = _edges(scfg, "routes")
            for rid, rcfg in scene_routes.items():
                ref = f"{sid}.{rid}"
                _check_id(rid, f"路线 {ref}")
                if not isinstance(rcfg, dict):
                    raise EntityRegistryError(f"路线 {ref} 须为表")
                self.movement_facts[ref] = self._build_route(sid, rid, ref, rcfg)
                if rcfg.get("bidirectional"):
                    rrid, rrcfg = self._reverse_route_cfg(sid, rid, ref, rcfg)
                    rref = f"{sid}.{rrid}"
                    if rrid in scene_routes or rref in self.movement_facts:
                        raise EntityRegistryError(
                            f"路线 {ref} 声明 bidirectional，但反向路线 {rref} 已显式定义，二者只能留其一"
                        )
                    self.movement_facts[rref] = self._build_route(sid, rrid, rref, rrcfg)

    @staticmethod
    def _reverse_route_cfg(sid: str, rid: str, ref: str, rcfg: dict):
        """由 bidirectional 步行路线派生反向路线配置。

        约束：from 须为具体锚点（区域起点 `场景.*` 的接近走段无反向意义）；
        不允许显式 points（点序列无法机械反转）；time/walk_mode/到达偏移
        可用 reverse_time/reverse_walk_mode/reverse_to_offset 覆盖，缺省与正向一致。
        """
        frm_text, to_text = str(rcfg.get("from") or ""), str(rcfg.get("to") or "")
        if frm_text.endswith(".*"):
            raise EntityRegistryError(
                f"路线 {ref} 的 from 为区域起点（{frm_text}），接近走段无反向意义，不能声明 bidirectional"
            )
        if rcfg.get("points") is not None:
            raise EntityRegistryError(
                f"路线 {ref} 写了显式 points，点序列无法机械反转，不能声明 bidirectional（请显式写两条路线）"
            )
        frm_anchor, to_anchor = frm_text.split(".")[-1], to_text.split(".")[-1]
        rrid = f"{to_anchor}_to_{frm_anchor}"
        rrcfg = {
            k: copy.deepcopy(v)
            for k, v in rcfg.items()
            if k not in ("bidirectional", "reverse_time", "reverse_walk_mode", "reverse_to_offset")
        }
        rrcfg["from"], rrcfg["to"] = to_text, frm_text
        if "reverse_time" in rcfg:
            rrcfg["time"] = rcfg["reverse_time"]
        if "reverse_walk_mode" in rcfg:
            rrcfg["walk_mode"] = rcfg["reverse_walk_mode"]
        if "reverse_to_offset" in rcfg:
            rrcfg["to_offset"] = copy.deepcopy(rcfg["reverse_to_offset"])
        else:
            rrcfg.pop("to_offset", None)
        return rrid, rrcfg

    def _build_route(self, sid: str, rid: str, ref: str, rcfg: dict) -> Route:
        base_path = f"{_SCENES_PREFIX}.{sid}.edges.routes.{rid}"
        frm_text = rcfg.get("from")
        try:
            frm = self.parse_state(frm_text)
            frm_area = frm.area
        except SceneUnavailableError as e:
            frm, frm_area = None, e.scene_id
        except EntityRegistryError as e:
            raise EntityRegistryError(f"路线 {ref} 的 from {frm_text!r} 无法解析：{e}") from None
        if frm is not None and frm.kind == "anchor" and frm_area != sid:
            raise EntityRegistryError(
                f"路线 {ref} 的 from '{frm_text}' 不属于场景 {sid}，路线应声明在 {frm_area} 场景配置中"
            )
        if frm is None or frm.kind not in ("anchor", "region") or frm_area != sid:
            raise EntityRegistryError(
                f"路线 {ref} 的 from '{frm_text}' 须为场景 {sid} 内的锚点或 '{sid}.*'"
                f"（区域起点 = 场景内任意位置出发的接近走段；不允许其他场景/层级的区域）"
            )
        # 路线级字段必填："这段怎么走、走多久"是腿的属性
        time = rcfg.get("time")
        if isinstance(time, bool) or not isinstance(time, (int, float)) or time < 0:
            raise EntityRegistryError(f"路线 {ref} 缺少 time（路线级耗时秒数必填，非负数），收到 {time!r}")
        walk_mode = rcfg.get("walk_mode")
        if isinstance(walk_mode, bool) or not isinstance(walk_mode, int):
            raise EntityRegistryError(f"路线 {ref} 缺少 walk_mode（路线级走法必填，整数），收到 {walk_mode!r}")
        todos = list(collect_todos(rcfg, base_path))
        unavailable = None
        to_text = rcfg.get("to")
        to = None
        try:
            to = self.parse_state(to_text)
            if to.kind != "anchor" or to.area != sid:
                raise EntityRegistryError(
                    f"须为场景 {sid} 内的具体锚点，收到 '{to_text}'（跨场景移动由导航图自动拼接路线/传送边）"
                )
        except SceneUnavailableError as e:
            unavailable = str(e)
        except EntityRegistryError as e:
            raise EntityRegistryError(f"路线 {ref} 的 to {to_text!r} 无法解析：{e}") from None

        raw_points = rcfg.get("points")
        points = []
        if raw_points is None:
            if to is not None:
                # 缺省 = 用 to 锚点的接近数据直接走
                point, ref_todos = self._default_point(sid, to, time, walk_mode, ref, rcfg.get("to_offset"))
                points.append(point)
                todos.extend(ref_todos)
        else:
            if not isinstance(raw_points, list) or not raw_points:
                raise EntityRegistryError(f"路线 {ref} 的 points 须为非空列表（或省略以锚点接近数据直走）")
            for i, p in enumerate(raw_points):
                where = f"路线 {ref} points[{i}]"
                try:
                    point, ref_todos = self._build_point(p, where, f"{base_path}.points[{i}]", time, walk_mode)
                except SceneUnavailableError as e:
                    unavailable = unavailable or str(e)
                    continue
                points.append(point)
                todos.extend(ref_todos)
        return MovementFact(
            ref, sid, rid, frm, to, time, walk_mode, tuple(points), unavailable, tuple(dict.fromkeys(todos))
        )

    # ── 作业轨迹 ──

    def work_track(self, route_id: str, content: dict) -> WorkTrack:
        """把 routes/*.yaml 的 execution 内容解析为 WorkTrack（不解析成绝对坐标）。

        新格式点位必须写 `anchor: <场景>.<锚点>`，可选 `offset: [x, y]`；
        禁止在点位上直接写 mini_coords/coords。该方法只使用当前注册表闭包中的
        场景/锚点，闭包外场景按既有规则延迟报 SceneUnavailableError。
        """
        if not isinstance(content, dict):
            raise EntityRegistryError(f"作业轨迹 {route_id} 内容须为表")
        if content.get("type", "execution") != "execution":
            raise EntityRegistryError(f"作业轨迹 {route_id} 类型须为 execution，收到 {content.get('type')!r}")
        scene = content.get("scene")
        if not isinstance(scene, str) or not scene:
            raise EntityRegistryError(f"作业轨迹 {route_id} 缺少 scene（作业轨迹必须归属具体场景）")
        if scene not in self.scenes:
            self._raise_unknown_scene(scene, f"作业轨迹 {route_id}")
        purpose = content.get("purpose")
        if purpose in ("navigation", "transfer", "stigmata_transfer"):
            raise EntityRegistryError(
                f"作业轨迹 {route_id} 的 purpose={purpose!r} 属于纯导航/转移，应迁移为移动事实，不能保存为作业轨迹"
            )
        raw_points = content.get("points")
        if not isinstance(raw_points, list) or not raw_points:
            raise EntityRegistryError(f"作业轨迹 {route_id} 缺少非空 points")
        points = []
        todos = list(collect_todos(content, f"war3.jiubing2.routes.{route_id}"))
        for i, p in enumerate(raw_points):
            where = f"作业轨迹 {route_id} points[{i}]"
            if not isinstance(p, dict):
                raise EntityRegistryError(f"{where} 须为表")
            inline = [f for f in _WALK_FIELDS if f in p]
            if inline:
                raise EntityRegistryError(
                    f"{where} 含内联绝对坐标字段 {inline}：作业轨迹只能写 anchor/offset，坐标必须定义在锚点上"
                )
            anchor_text = p.get("anchor")
            if not isinstance(anchor_text, str) or not anchor_text:
                raise EntityRegistryError(f"{where} 缺少 anchor 引用（格式 <场景>.<锚点>）")
            try:
                anchor_state = self.parse_state(anchor_text)
            except EntityRegistryError as e:
                raise EntityRegistryError(f"{where} 的 anchor {anchor_text!r} 无法解析：{e}") from None
            if anchor_state.kind != "anchor" or anchor_state.area != scene:
                raise EntityRegistryError(f"{where} 的 anchor {anchor_text!r} 须为场景 {scene} 内具体锚点")
            offset = _check_coords(p.get("offset", [0, 0]), f"{where} 的 offset")
            for ai, action in enumerate(p.get("actions") or []):
                if not isinstance(action, dict):
                    raise EntityRegistryError(f"{where} actions[{ai}] 须为表")
                action_inline = [f for f in ("mini_coords", "coords", "target_coords") if f in action]
                if action_inline:
                    raise EntityRegistryError(
                        f"{where} actions[{ai}] 含内联绝对坐标字段 {action_inline}：动作目标也必须写 anchor/offset"
                    )
            data = {k: copy.deepcopy(v) for k, v in p.items() if k not in ("anchor", "offset", "todo")}
            entry, epath = self._anchor_entry(scene, anchor_state.anchor)
            todos.extend(collect_todos(entry, epath) if entry else [])
            points.append(WorkTrackPoint(anchor_state, offset, data, epath))
        return WorkTrack(
            route_id,
            str(content.get("name") or route_id),
            scene,
            str(purpose or ""),
            tuple(points),
            content.get("return_anchor"),
            tuple(dict.fromkeys(todos)),
        )

    def resolve_work_track_points(self, route_id: str, content: dict) -> list:
        """把新格式作业轨迹解析为运行层旧 points 视图（坐标由锚点派生）。

        这是迁移期兼容出口：配置存储只存 anchor/offset，注入到任务运行节点的
        points 仍是既有执行器认识的 mini_coords/coords 字典。
        """
        track = self.work_track(route_id, content)
        resolved = []
        for point in track.points:
            anchor = self.scenes[track.scene].anchor(point.anchor.anchor)
            if anchor.mini_coords is None or anchor.coords is None:
                raise EntityRegistryError(
                    f"作业轨迹 {route_id} 引用的锚点 {point.anchor} 缺少接近坐标（mini_coords/coords）"
                )
            data = copy.deepcopy(point.data)
            data["mini_coords"] = list(anchor.mini_coords)
            data["coords"] = [anchor.coords[0] + point.offset[0], anchor.coords[1] + point.offset[1]]
            for action in data.get("actions") or []:
                if not isinstance(action, dict) or ("anchor" not in action and "target_anchor" not in action):
                    continue
                ref_key = "target_anchor" if "target_anchor" in action else "anchor"
                coord_key = "target_coords" if ref_key == "target_anchor" else "coords"
                action_anchor = self.parse_state(action.pop(ref_key))
                if action_anchor.kind != "anchor" or action_anchor.area != track.scene:
                    raise EntityRegistryError(
                        f"作业轨迹 {route_id} 的动作锚点 {action_anchor} 须为场景 {track.scene} 内具体锚点"
                    )
                action_offset = _check_coords(action.pop("offset", [0, 0]), f"作业轨迹 {route_id} 动作 offset")
                target_anchor = self.scenes[track.scene].anchor(action_anchor.anchor)
                if target_anchor.coords is None:
                    raise EntityRegistryError(f"作业轨迹 {route_id} 的动作锚点 {action_anchor} 缺少 coords")
                action[coord_key] = [
                    target_anchor.coords[0] + action_offset[0],
                    target_anchor.coords[1] + action_offset[1],
                ]
            resolved.append(data)
        return resolved

    def _build_work_tracks(self, raw):
        """构建作业轨迹索引。

        `_work_tracks` 是配置加载管线注入的派生元数据（id -> routes/*.yaml 的
        execution 内容），不是用户直接编辑的配置路径。作业轨迹只用于作业执行，
        绝不加入 navigation_edges。
        """
        if not isinstance(raw, dict):
            raise EntityRegistryError(f"war3.jiubing2._work_tracks 须为表，收到 {raw!r}")
        for route_id, content in raw.items():
            _check_id(route_id, f"作业轨迹 {route_id}")
            self.work_tracks[route_id] = self.work_track(route_id, content)

    def _build_navigation_edges(self):
        """由物品落点、场景内路线与传送边构建局内导航图。

        - 物品边：物品有 landing 时，视为从落点所在层级区域（如 ingame.*）出发的单向边；
          是否持有/有快捷键不在注册表判断，由运行侧传入 allowed_items 过滤
        - 路线边：场景内路线按声明方向执行；不假设反向可执行
        - 传送边：只有显式 to 的条目参与寻路；reach 枢纽边因没有具体落点，暂不参与自动执行
        """
        edges = []
        for item in self.items:
            landing = self._landings.get(item.key)
            if not isinstance(landing, State):
                continue
            scene = self.scenes.get(landing.area)
            if scene is None:
                continue
            todos = list(self.items.item_todos(item.key))
            anchor_entry, anchor_path = self._anchor_entry(landing.area, landing.anchor)
            if anchor_entry:
                todos.extend(collect_todos(anchor_entry, anchor_path))
            edge = NavigationEdge(
                "item",
                item.key,
                State("region", scene.layer),
                landing,
                float(item.delay or 0),
                item,
            )
            if todos:
                self.unavailable_navigation_edges.append({"edge": edge, "todos": tuple(dict.fromkeys(todos))})
                continue
            edges.append(edge)

        for route in self.movement_facts.values():
            if route.unavailable_reason or route.to is None:
                continue
            edge = NavigationEdge("route", route.ref, route.from_, route.to, float(route.time), route)
            if route.todos:
                self.unavailable_navigation_edges.append({"edge": edge, "todos": route.todos})
                continue
            edges.append(edge)

        for sid, scfg in self._scenes_cfg.items():
            for tid, entry in _edges(scfg, "teleport").items():
                if not isinstance(entry, dict) or not entry.get("to"):
                    continue
                try:
                    frm = self.parse_state(f"{sid}.{tid}")
                except EntityRegistryError:
                    continue  # 无同键锚点的交互条目没有可执行接近点，不参与自动导航
                try:
                    to = self.parse_state(entry["to"])
                except SceneUnavailableError:
                    continue
                if to.kind != "anchor":
                    continue
                cost = entry.get("time")
                if isinstance(cost, bool) or not isinstance(cost, (int, float)) or cost < 0:
                    cost = 0
                edge = NavigationEdge("teleport", f"{sid}.{tid}", frm, to, float(cost), entry)
                epath = f"{_SCENES_PREFIX}.{sid}.edges.teleport.{tid}"
                todos = collect_todos(entry, epath)
                for endpoint in (frm, to):
                    anchor_entry, anchor_path = self._anchor_entry(endpoint.area, endpoint.anchor)
                    if anchor_entry:
                        todos.extend(collect_todos(anchor_entry, anchor_path))
                if todos:
                    self.unavailable_navigation_edges.append({"edge": edge, "todos": tuple(dict.fromkeys(todos))})
                    continue
                edges.append(edge)

        self.navigation_edges = sorted(edges, key=lambda e: (e.kind, e.ref))

    def _build_session_edges(self, edges):
        """层间会话边（war3.jiubing2.edges.session.<id>）：如进游戏 kk_room→出生点、
        退游戏 ingame.*→kk_room。单向、显式 from/to（可为裸层级/区域/锚点）。"""
        for eid, e in ((edges or {}).get("session") or {}).items():
            epath = f"war3.jiubing2.edges.session.{eid}"
            if not isinstance(e, dict):
                raise EntityRegistryError(f"{epath} 须为表")
            _check_id(eid, epath)
            frm_text, to_text = e.get("from"), e.get("to")
            entry = {"desc": e.get("desc") or eid, "source": epath}
            t = e.get("time")
            if isinstance(t, bool) or not isinstance(t, (int, float)) or t < 0:
                raise EntityRegistryError(f"{epath} 缺少 time（耗时秒数必填，非负数），收到 {t!r}")
            entry["time"] = t
            for slot, text in (("from", frm_text), ("to", to_text)):
                try:
                    entry[slot] = self.parse_state(text)
                except SceneUnavailableError as e2:
                    entry[slot] = None
                    entry["unavailable"] = entry.get("unavailable") or str(e2)
                except EntityRegistryError as e2:
                    raise EntityRegistryError(f"{epath} 的 {slot} {text!r} 无法解析：{e2}") from None
            self.session_edges[eid] = entry

    def _default_point(self, sid: str, to: State, time, walk_mode, ref: str, to_offset=None):
        """无 points 路线的缺省走点：to 锚点接近数据 + to_offset/锚点 walk_offset。"""
        anchor = self.scenes[sid].anchor(to.anchor)
        if anchor.mini_coords is None or anchor.coords is None:
            raise EntityRegistryError(f"路线 {ref} 未写 points，且锚点 {to} 缺少接近坐标（mini_coords/coords）")
        off = (
            _check_coords(to_offset, f"路线 {ref} 的 to_offset")
            if to_offset is not None
            else (anchor.walk_offset or (0, 0))
        )
        data = {
            "mini_coords": list(anchor.mini_coords),
            "coords": [anchor.coords[0] + off[0], anchor.coords[1] + off[1]],
            "walk_mode": walk_mode,
            "time": time,
        }
        entry, epath = self._anchor_entry(sid, to.anchor)
        return RoutePoint("walk", data, epath), collect_todos(entry, epath) if entry else []

    def _build_point(self, p, where: str, path: str, route_time, route_walk_mode):
        if not isinstance(p, dict):
            raise EntityRegistryError(f"{where} 须为表")
        kinds = [
            k
            for k, hit in (
                ("teleport", "teleport" in p),
                ("npc", "npc" in p),
                ("walk", any(f in p for f in _WALK_FIELDS)),
            )
            if hit
        ]
        if len(kinds) != 1:
            raise EntityRegistryError(
                f"{where} 点类型不明确：须恰好是走点（{'/'.join(_WALK_FIELDS)}）、teleport 或 npc 之一，"
                f"当前识别为 {kinds or '无'}"
            )
        kind = kinds[0]
        if kind == "walk":
            self._require(p, _WALK_FIELDS, where)
            data = {k: copy.deepcopy(v) for k, v in p.items() if k != "todo"}
            # walk_mode/time 缺省取路线级值（多点路线需要分段计时时点内可显式写）
            data.setdefault("walk_mode", route_walk_mode)
            data.setdefault("time", route_time)
            return RoutePoint("walk", data, path), []
        if kind == "teleport":
            entry, epath = self._lookup_entry(p["teleport"], "teleport", where)
            data = {k: copy.deepcopy(v) for k, v in entry.items() if k != "todo"}
            # 边写 trigger/walk_mode/time/to；圈的位置（mini_coords/coords）从同键锚点合并
            sid2, tid = p["teleport"].split(".")
            aent = (self._scenes_cfg[sid2].get("anchors") or {}).get(tid) or {}
            for f in ("mini_coords", "coords"):
                if f not in data and f in aent:
                    data[f] = copy.deepcopy(aent[f])
            self._merge_teleport_approach(data, sid2, entry)
            self._require(data, _TELEPORT_FIELDS, f"{where} 引用的传送条目 {epath}（含同键锚点合并的接近坐标）")
            todos = collect_todos(entry, epath)
            apath = f"{_SCENES_PREFIX}.{sid2}.anchors.{tid}"
            todos += collect_todos(aent, apath)
            return RoutePoint("teleport", data, epath), todos
        entry, epath = self._lookup_entry(p["npc"], "npcs", where)
        self._require(entry, _WALK_FIELDS, f"{where} 引用的 NPC 锚点 {epath}")
        offset = entry.get("walk_offset") or [0, 0]
        coords = [entry["coords"][0] + offset[0], entry["coords"][1] + offset[1]]
        data = {k: copy.deepcopy(entry[k]) for k in _WALK_FIELDS}
        data["coords"] = coords
        # walk_mode/time 是边属性：npc 点直接取路线级值
        data["walk_mode"] = route_walk_mode
        data["time"] = route_time
        if "desc" in entry:
            data["desc"] = entry["desc"]
        return RoutePoint("walk", data, epath), collect_todos(entry, epath)

    def _lookup_entry(self, text, table: str, where: str):
        """解析 `<场景id>.<条目键>` 引用到 scenes.<场景>.<table>.<键>（npc 点指向锚点条目）。"""
        parts = text.split(".") if isinstance(text, str) else []
        if len(parts) != 2 or not all(_ID_RE.match(s) for s in parts):
            raise EntityRegistryError(f"{where} 的 {table} 引用 {text!r} 须写成 <场景id>.<条目键>")
        sid, key = parts
        if sid not in self._scenes_cfg:
            self._raise_unknown_scene(sid, f"{where} 的引用 '{text}'")
        if table == "npcs":
            # npc 与锚点已统一：npc 点解析 scenes.<sid>.anchors.<key>
            entry = (self._scenes_cfg[sid].get("anchors") or {}).get(key)
            epath = f"{_SCENES_PREFIX}.{sid}.anchors.{key}"
        elif table == "teleport":
            entry = _edges(self._scenes_cfg[sid], "teleport").get(key)
            epath = f"{_SCENES_PREFIX}.{sid}.edges.teleport.{key}"
        else:
            entry = (self._scenes_cfg[sid].get(table) or {}).get(key)
            epath = f"{_SCENES_PREFIX}.{sid}.{table}.{key}"
        if not isinstance(entry, dict):
            raise EntityRegistryError(f"{where} 引用的 {epath} 不存在")
        return entry, epath

    @staticmethod
    def _require(entry: dict, fields: tuple, what: str):
        missing = [f for f in fields if f not in entry]
        if missing:
            raise EntityRegistryError(f"{what} 缺少字段 {missing}")

    def _raise_unknown_scene(self, sid: str, context: str):
        if self._strict:
            raise EntityRegistryError(f"{context} 中的场景 '{sid}' 不存在（全量校验未找到 {_SCENES_PREFIX}.{sid}）")
        raise SceneUnavailableError(
            sid, f"{context} 中的场景 '{sid}' 不在当前配置闭包，需要 extends {_SCENES_PREFIX}.{sid}"
        )

    # ── 状态解析与范围包含 ──

    def _resolve_area(self, text: str, full: str):
        hit = self._areas.get(text)
        if hit is not None:
            return hit
        if text == WILDCARD:
            raise EntityRegistryError(f"位置 '{full}' 的区域段不能为保留字 *")
        if _ID_RE.match(text):
            self._raise_unknown_scene(text, f"位置 '{full}'")
        raise EntityRegistryError(
            f"位置 '{full}' 中的未知区域 '{text}'（可能未 extends 对应场景配置 {_SCENES_PREFIX}.<场景id>）"
        )

    def _layer_has_scenes(self, lid: str) -> bool:
        return any(s.layer == lid for s in self.scenes.values())

    def parse_state(self, text: Union[str, State]) -> State:
        """解析位置文本为规范状态（每段接受 id / 显示名 / 别名）。"""
        if isinstance(text, State):
            return text
        if not isinstance(text, str) or not text:
            raise EntityRegistryError(f"位置须为非空字符串，收到 {text!r}")
        parts = text.split(".")
        if len(parts) > 2:
            raise EntityRegistryError(f"位置 '{text}' 只能写两段（<区域>.<锚点> / <区域>.* / <层级>）")
        area = self._resolve_area(parts[0], text)
        if len(parts) == 1:
            if isinstance(area, Layer):
                if self._layer_has_scenes(area.id):
                    raise EntityRegistryError(f"层级 '{text}' 下有场景，应写成 '{text}.*' 或 '<场景>.<锚点>'")
                return State("bare", area.id)
            raise EntityRegistryError(f"场景 '{text}' 不能单独使用，应写成 '{text}.*' 或 '{text}.<锚点>'")
        sub = parts[1]
        if sub == WILDCARD:
            if isinstance(area, Layer) and not self._layer_has_scenes(area.id):
                raise EntityRegistryError(f"层级 '{parts[0]}' 没有场景，直接写 '{parts[0]}'，不加 .*")
            return State("region", area.id)
        if isinstance(area, Layer):
            hint = self._anchor_hint(area.id, sub)
            raise EntityRegistryError(
                f"位置 '{text}'：层级不挂锚点，锚点须写在场景下（如 {hint}），或写 '{parts[0]}.*'"
            )
        anchor = self._anchor_index[area.id].get(sub)
        if anchor is None:
            raise EntityRegistryError(f"位置 '{text}'：锚点 '{sub}' 在{area.name}（{area.id}）中不存在")
        return State("anchor", area.id, anchor.id)

    def _anchor_hint(self, lid: str, sub: str) -> str:
        for s in self.scenes.values():
            if s.layer == lid:
                a = self._anchor_index[s.id].get(sub)
                if a is not None:
                    return f"'{s.name}.{a.name}'"
        return "'<场景>.<锚点>'"

    def display(self, state: Union[str, State]) -> str:
        """状态的显示形式（如 森之城.狄安娜 / 局内.* / KK房间）。"""
        st = self.parse_state(state)
        if st.kind == "bare":
            return self.layers[st.area].name
        area = self.layers.get(st.area) or self.scenes[st.area]
        if st.kind == "region":
            return f"{area.name}.{WILDCARD}"
        return f"{area.name}.{self.scenes[st.area].anchor(st.anchor).name}"

    def _area_in(self, r: str, x: str) -> bool:
        """区域 r ⊆ 区域 x：相同，或 r 是场景且属于层级 x。"""
        return r == x or (r in self.scenes and self.scenes[r].layer == x)

    def covers(self, required: Union[str, State], provided: Union[str, State]) -> bool:
        """位置 provided 是否落在范围 required 内（规则见 design D5）。"""
        req, prov = self.parse_state(required), self.parse_state(provided)
        if req.kind == "anchor":
            return prov == req
        if req.kind == "region":
            return prov.kind in ("anchor", "region") and self._area_in(prov.area, req.area)
        return prov.kind == "bare" and prov.area == req.area

    # ── 查询 ──

    def scene(self, ref: str) -> Scene:
        hit = self._resolve_area(ref, ref)
        if not isinstance(hit, Scene):
            raise EntityRegistryError(f"'{ref}' 是层级而非场景")
        return hit

    def anchor(self, state: Union[str, State]) -> Anchor:
        st = self.parse_state(state)
        if st.kind != "anchor":
            raise EntityRegistryError(f"'{state}' 不是具体位置")
        return self.scenes[st.area].anchor(st.anchor)

    def position_refs_with_tag(self, tag: str) -> list:
        """返回带指定语义标签的具体位置引用（`<场景>.<锚点>`，稳定排序）。"""

        refs = []
        for scene in self.scenes.values():
            for anchor in scene.anchors:
                if tag in anchor.tags:
                    refs.append(f"{scene.id}.{anchor.id}")
        return sorted(refs)

    def position_has_tag(self, position: Union[str, State], tag: str) -> bool:
        """具体位置是否带指定语义标签；区域/层级位置返回 False。"""

        try:
            anchor = self.anchor(position)
        except EntityRegistryError:
            return False
        return tag in (anchor.tags or ())

    def landing(self, item_ref: Union[str, int]) -> Optional[State]:
        """物品落点状态；无 landing 返回 None，落点场景不在闭包时报错。"""
        item = self.items.item(item_ref)
        hit = self._landings.get(item.key)
        if isinstance(hit, SceneUnavailableError):
            raise SceneUnavailableError(hit.scene_id, f"物品 {item.key} 的落点不可用：{hit}")
        return hit

    def teleports(self, sid: str) -> dict:
        """场景内的传送条目（id -> 条目配置），场景不在闭包或无条目时返回 {}。"""
        return _edges(self._scenes_cfg.get(sid) or {}, "teleport")

    def teleport_to(self, ref: str) -> Optional[State]:
        """传送条目的 to 解析为落点状态；条目无 to 返回 None，目标场景不在闭包时报错。"""
        entry, epath = self._lookup_entry(ref, "teleport", f"传送边 '{ref}'")
        to_text = entry.get("to")
        if to_text is None:
            return None
        st = self.parse_state(to_text)
        if st.kind != "anchor":
            raise EntityRegistryError(f"{epath} 的 to {to_text!r} 须为具体位置（<场景>.<锚点>）")
        return st

    def teleport_point(self, ref: str) -> dict:
        """传送边执行视图：edges.teleport 字段 + 同键锚点的圈坐标。

        供编排器执行显式 teleport 步骤；字段完整性要求与注册表路线中的 teleport 点一致。
        """
        entry, epath = self._lookup_entry(ref, "teleport", f"传送边 '{ref}'")
        sid, tid = ref.split(".")
        anchor = (self._scenes_cfg[sid].get("anchors") or {}).get(tid) or {}
        data = {k: copy.deepcopy(v) for k, v in entry.items() if k != "todo"}
        for field_name in ("mini_coords", "coords"):
            if field_name not in data and field_name in anchor:
                data[field_name] = copy.deepcopy(anchor[field_name])
        self._merge_teleport_approach(data, sid, entry)
        self._require(data, _TELEPORT_FIELDS, f"传送边 {epath}（含同键锚点合并的接近坐标）")
        return data

    def route_entries(self, sid: str) -> dict:
        """场景内路线原始配置（id -> 条目），供工具读取 Registry 未收录的附加字段。"""
        return _edges(self._scenes_cfg.get(sid) or {}, "routes")

    def movement_fact(self, ref: str) -> MovementFact:
        """按 `<场景id>.<连接id>` 查场景内步行连接事实。"""
        r = self.movement_facts.get(ref)
        if r is None:
            sid = ref.split(".", 1)[0]
            if sid not in self._scenes_cfg and _ID_RE.match(sid):
                self._raise_unknown_scene(sid, f"移动事实 '{ref}'")
            raise EntityRegistryError(f"未知路线/移动事实 '{ref}'")
        if r.unavailable_reason:
            raise SceneUnavailableError(ref, f"移动事实 {ref} 在当前配置闭包不可用：{r.unavailable_reason}")
        return r

    def route(self, ref: str) -> Route:
        """兼容旧接口：按 `<场景id>.<路线id>` 查场景内步行连接事实。"""
        return self.movement_fact(ref)

    def routes_from(self, state: Union[str, State]) -> list:
        """当前位置可用的路线（route.from_ 覆盖该位置，且路线在本闭包可用）。"""
        st = self.parse_state(state)
        return [r for r in self.routes.values() if not r.unavailable_reason and self.covers(r.from_, st)]

    def find_path(self, start: Union[str, State], destination: Union[str, State], allowed_items=None) -> NavigationPath:
        """在局内导航图中搜索 start → destination 的最短路径。

        边代价取物品 delay / 路线 time / 传送 time；第一排序键为总耗时，第二排序键为边数。
        `allowed_items=None` 表示不限制物品边；传入空集合则表示没有任何旅行物品可用。
        目的地写区域（如 forest_city.*）时，到达该区域覆盖的任意状态即视为成功。
        """
        start_state = self.parse_state(start)
        dest_state = self.parse_state(destination)
        allowed = None
        if allowed_items is not None:
            allowed = {self.items.item(ref).key for ref in allowed_items}

        # (累计耗时, 边数) 双键最短路；边数是平局时的稳定性/简洁性优化
        best = {start_state: (0.0, 0)}
        previous = {}  # state -> (prev_state, NavigationEdge)
        queue = [(0.0, 0, 0, start_state)]
        counter = 0
        end_state = None

        while queue:
            cost, edge_count, _, current = heapq.heappop(queue)
            if best.get(current) != (cost, edge_count):
                continue
            if self.covers(dest_state, current):
                end_state = current
                break
            for edge in self.navigation_edges:
                if edge.kind == "item" and allowed is not None and edge.ref not in allowed:
                    continue
                if not self.covers(edge.from_, current):
                    continue
                next_cost = cost + edge.time
                next_count = edge_count + 1
                candidate = (next_cost, next_count)
                if candidate >= best.get(edge.to, (float("inf"), float("inf"))):
                    continue
                best[edge.to] = candidate
                previous[edge.to] = (current, edge)
                counter += 1
                heapq.heappush(queue, (next_cost, next_count, counter, edge.to))

        if end_state is None:
            missing = []
            for item in self.unavailable_navigation_edges[:5]:
                edge = item["edge"]
                first = item["todos"][0] if item["todos"] else None
                if first is not None:
                    fields = "整条" if first.fields is None else ",".join(first.fields)
                    missing.append(f"{edge.kind}:{edge.ref}（{first.path} 的 {fields} 待实测）")
                else:
                    missing.append(f"{edge.kind}:{edge.ref}")
            detail = "；不可用缺项事实: " + "、".join(missing) if missing else ""
            raise EntityRegistryError(
                f"无法从 {self.display(start_state)} 导航到 {self.display(dest_state)}："
                "当前配置闭包、移动事实/传送边或可用旅行物品无法组成可达路径" + detail
            )

        edges = []
        cursor = end_state
        while cursor != start_state:
            prev_state, edge = previous[cursor]
            edges.append(edge)
            cursor = prev_state
        edges.reverse()
        return NavigationPath(start_state, dest_state, tuple(edges), sum(e.time for e in edges))

    def item_todos(self, ref: Union[str, int]) -> list:
        return self.items.item_todos(ref)

    def route_todos(self, ref: str) -> list:
        """路线用到的占位：路线本身 + 各点 + 被引用的传送/NPC 条目。"""
        return list(self.route(ref).todos)


def _cmd_check() -> int:
    try:
        reg = EntityRegistry.load_all()
    except EntityRegistryError as e:
        print(f"实体注册表全量校验失败：{e}")
        return 1
    print(
        f"实体注册表全量校验通过：物品 {len(list(reg.items))}、层级 {len(reg.layers)}、"
        f"场景 {len(reg.scenes)}、路线 {len(reg.routes)}"
    )
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        sys.exit(_cmd_check())
    print("用法：python -m GameBot.runner.business.war3.jiubing2.entity_registry check")
    sys.exit(2)
