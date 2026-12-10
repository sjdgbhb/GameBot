"""路线图渲染 — 由实体注册表生成 Mermaid 流程图。

纯数据工具：以 EntityRegistry.load_all() 为唯一数据源，图即运行时所见，
场景/物品配置改动后重新生成即可，无需手维护图形文件。

用法：
    uv run python -m GameBot.runner.business.war3.jiubing2.route_graph            # Mermaid 输出到 stdout
    uv run python -m GameBot.runner.business.war3.jiubing2.route_graph -o a.mmd   # 写入文件

预览：粘贴进 https://mermaid.live ，或在支持 Mermaid 的 Markdown 预览中
（VS Code 可装 Markdown Preview Mermaid Support）查看；design.md 内嵌 ```mermaid 代码块亦可。

边的画法与标签（简洁可读：种类 + 移动方式/耗时/前置）：
- 场景内路线实线 -->（按声明方向与 points 顺序执行；from 可为 场景.* 表示任意位置出发的接近走段），
  标签 = 走法+耗时；含转场腿的路线同样有向。到达传送圈必须走具体路线，无隐式 .* 接近
- 传送边实线（trigger=walk 踩圈）：单向 -->，两端互指合并为一条 <-->；标签 = 传送圈+耗时
- 右键传送边虚线 -.->（trigger=click，单向，常有前置如传送戒指），标签 = 右键传送+耗时+前置
- 枢纽边虚线 -.->（reach=<区域>：复活石技能传送板/森林圈等可达整片区域），标签 = 说明+耗时
- 物品边虚线 -.->（单向，前置 = 背包持有 + cd 可用），标签 = 物品名+耗时+cd
- 会话边实线 -->（层间单向：进游戏 kk_room→出生点含读图+选英雄；退游戏 ingame.*→kk_room）
"""

from __future__ import annotations

import sys
from typing import Optional

from GameBot.runner.business.war3.jiubing2.entity_registry import (
    EntityRegistry,
    EntityRegistryError,
    State,
)

_WALK_MODE_LABEL = {0: "右键", 1: "A+左键", 2: "M+左键"}
_TP_EDGE_LABEL = {"walk": "传送圈", "click": "右键传送"}


def _node_id(kind: str, *parts: str) -> str:
    return "_".join((kind, *parts))


def _region_node(reg: EntityRegistry, st: State) -> str:
    """区域状态（`a.*` / 裸层级）对应的节点 id。"""
    if st.kind == "bare":
        return _node_id("L", st.area)
    return _node_id("W", st.area)


def _state_node(reg: EntityRegistry, st: State) -> str:
    if st.kind == "anchor":
        # 传送圈自身也是锚点时（出口侧落点），归入传送节点，避免一圈两节点
        if st.anchor in reg.teleports(st.area):
            return _node_id("T", st.area, st.anchor)
        return _node_id("A", st.area, st.anchor)
    return _region_node(reg, st)


def _point_node(reg: EntityRegistry, point) -> Optional[str]:
    """路线点对应的图节点：teleport→圈节点，npc→锚点节点（已注册时），走点→None。"""
    # teleport 点 source 形如 war3.jiubing2.scenes.<sid>.edges.teleport.<key>
    # npc 点 source 形如 war3.jiubing2.scenes.<sid>.anchors.<key>
    parts = point.source.split(".")
    if len(parts) < 3:
        return None
    sid, table, key = parts[-3], parts[-2], parts[-1]
    if point.kind == "teleport" and table == "teleport" and len(parts) >= 4:
        return _node_id("T", parts[-4], key)
    if point.kind == "walk" and table == "anchors":
        scene = reg.scenes.get(sid)
        if scene and scene.anchor(key):
            return _state_node(reg, State("anchor", sid, key))  # 圈锚点归 T 节点
    return None


def _route_legs(reg: EntityRegistry, route) -> list:
    """路线沿点展开为腿序列 [from_node, to_node, kind, time|None]。

    kind：walk（普通走段）/ tp（上一节点是传送圈，该腿含跨场景转场）。
    走点没有对应节点，耗时折入下一条腿；传送圈自己的 time 记在它出发的腿上。
    """
    legs = []
    prev = _state_node(reg, route.from_)
    pending: list = []  # 当前腿累积的点耗时
    tp_depart = False
    for p in route.points:
        node = _point_node(reg, p)
        t = p.data.get("time")
        if node is None or node == prev:
            pending.append(t)
            continue
        if p.kind == "teleport":
            # 到达圈的腿只含途经走点耗时；圈自己的 time（转场）记到出发腿上
            legs.append([prev, node, "tp" if tp_depart else "walk", pending])
            prev, pending, tp_depart = node, [t], True
        else:
            legs.append([prev, node, "tp" if tp_depart else "walk", pending + [t]])
            prev, pending, tp_depart = node, [], False
    if route.to is not None:
        node = _state_node(reg, route.to)
        if node != prev:
            legs.append([prev, node, "tp" if tp_depart else "walk", pending])
    for leg in legs:
        vals = [x for x in leg[3] if isinstance(x, (int, float))]
        leg[3] = sum(vals) if vals else None
    return legs


def _edge_op(a: str, b: str, label: str, kind: str) -> str:
    if kind == "tp":
        return f'{a} ==>|"{label}"| {b}'
    return f'{a} -->|"{label}"| {b}'


def render_mermaid(reg: EntityRegistry) -> str:
    lines = ["flowchart LR"]

    # 裸层级（无场景的层级，如 kk_room）——无入边即不可达
    scene_layers = {s.layer for s in reg.scenes.values()}
    for layer in reg.layers.values():
        if layer.id not in scene_layers:
            lines.append(f'  {_node_id("L", layer.id)}["{layer.name} {layer.id}"]')

    # 局内区域节点（物品边的隐式起点）
    landings = [(it, reg.landing(it.key)) for it in reg.items]
    landings = [(it, st) for it, st in landings if st is not None]
    if landings:
        lines.append('  W_ingame(["局内任意 ingame.*"])')

    # 场景子图：锚点 + 传送条目（含区域节点，传送接近边引用；无节点场景跳过）
    for scene in reg.scenes.values():
        anchors = {a.id: a for a in scene.anchors}
        tp_ids = set(reg.teleports(scene.id))
        need_region = any(
            r.from_ is not None and r.from_.kind == "region" for r in reg.routes.values() if r.scene == scene.id
        )
        nodes = [
            f'    {_node_id("A", scene.id, aid)}["{a.name}<br>{aid}"]'
            for aid, a in anchors.items()
            if aid not in tp_ids
        ]
        for tid, entry in sorted(reg.teleports(scene.id).items()):
            anchor = anchors.get(tid)
            label = anchor.name if anchor else (entry.get("desc") or tid)
            nodes.append(f"    {_node_id('T', scene.id, tid)}" + '{{"' + f"{label}<br>{tid}" + '"}}')
        if need_region:
            nodes.append(f'    {_node_id("W", scene.id)}["{scene.id}.* 任意位置"]')
        if not nodes:
            continue
        lines.append(f'  subgraph {_node_id("SG", scene.id)}["{scene.name} {scene.id}"]')
        lines.append("    direction TB")
        lines.extend(nodes)
        lines.append("  end")

    edges = []

    # 会话边（层间单向：进游戏 kk_room→出生点、退游戏 ingame.*→kk_room）
    for eid, e in sorted(reg.session_edges.items()):
        if e.get("unavailable") or e["from"] is None or e["to"] is None:
            continue
        a, b = _state_node(reg, e["from"]), _state_node(reg, e["to"])
        t = e.get("time")
        label = e.get("desc") or eid
        if isinstance(t, (int, float)):
            label = f"{label} ~{t:g}s"
        edges.append(f'  {a} -->|"{label}"| {b}')

    # 传送边：圈 to→ 对侧落点（触发即传，不画隐式接近——到达圈须走具体路线）；
    # trigger=walk 单向 -->、两端互指合并 <-->；trigger=click（右键物体，
    # 常有前置如传送戒指）单向虚线 -.->；reach=<区域> 画枢纽边 -.->（如技能传送板）
    tp_arcs: dict = {}  # (sid, tid) -> to State
    for scene in reg.scenes.values():
        for tid, entry in sorted(reg.teleports(scene.id).items()):
            to_text = entry.get("to")
            if to_text:
                tp_arcs[(scene.id, tid)] = reg.parse_state(to_text)

    emitted_mutual: set = set()
    for scene in reg.scenes.values():
        for tid, entry in sorted(reg.teleports(scene.id).items()):
            tnode = _node_id("T", scene.id, tid)
            trigger = entry.get("trigger", "walk")
            reach_text = entry.get("reach")
            if reach_text:
                reach = reg.parse_state(reach_text)
                label = entry.get("reach_desc") or entry.get("desc") or "枢纽"
                t = entry.get("time")
                if isinstance(t, (int, float)):
                    label = f"{label} ~{t:g}s"
                edges.append(f'  {tnode} -. "{label}" .-> {_state_node(reg, reach)}')
            to = tp_arcs.get((scene.id, tid))
            if to is None:
                continue
            t = entry.get("time")
            if trigger != "walk":
                kind = _TP_EDGE_LABEL.get(trigger, "传送")
                label = f"{kind} ~{t:g}s" if isinstance(t, (int, float)) else kind
                if entry.get("needs"):
                    label += f"（需{entry['needs']}）"
                edges.append(f'  {tnode} -. "{label}" .-> {_state_node(reg, to)}')
                continue
            # walk 传送圈：两端互指则合并为一条双向实线
            pair_key = frozenset(((scene.id, tid), (to.area, to.anchor)))
            rev = tp_arcs.get((to.area, to.anchor))
            mutual = rev is not None and rev.area == scene.id and rev.anchor == tid
            if mutual:
                if pair_key in emitted_mutual:
                    continue
                emitted_mutual.add(pair_key)
                t2 = (reg.teleports(to.area).get(to.anchor) or {}).get("time")
                if isinstance(t2, (int, float)) and isinstance(t, (int, float)) and t2 != t:
                    label = f"传送圈 ~{t:g}s/~{t2:g}s"
                elif isinstance(t, (int, float)):
                    label = f"传送圈 ~{t:g}s"
                else:
                    label = "传送圈"
                edges.append(f'  {tnode} <-->|"{label}"| {_state_node(reg, to)}')
            else:
                label = f"传送圈 ~{t:g}s" if isinstance(t, (int, float)) else "传送圈"
                edges.append(f'  {tnode} -->|"{label}"| {_state_node(reg, to)}')

    # 场景内路线：沿点展开为腿链（途经传送圈显示为 ==> 转场腿）。
    # 路线按声明方向有向执行：points 顺序本身就是执行序列，不能默认可逆。
    for route in sorted(reg.routes.values(), key=lambda r: r.ref):
        if route.from_ is None:
            continue
        legs = _route_legs(reg, route)
        wm = _WALK_MODE_LABEL.get(route.walk_mode, f"walk{route.walk_mode}")
        for i, (a, b, kind, t) in enumerate(legs):
            label = f"移动事实·{wm} ~{route.time:g}s" if i == 0 else ""
            if i > 0 and t is not None:
                label = f"~{t:g}s"
            edges.append("  " + _edge_op(a, b, label, kind))

    # 作业轨迹：仅按点位锚点顺序画虚线链，明确标注“作业轨迹”；
    # 它们不参与导航寻路，也不与移动事实共用标签。
    for track in sorted(reg.work_tracks.values(), key=lambda t: t.id):
        nodes = []
        for point in track.points:
            node = _state_node(reg, point.anchor)
            if not nodes or nodes[-1] != node:
                nodes.append(node)
        for i, (a, b) in enumerate(zip(nodes, nodes[1:])):
            label = f"作业轨迹 {track.id}" if i == 0 else ""
            edges.append(f'  {a} -. "{label}" .-> {b}')

    # 物品边：ingame.* -.物品.-> landing（单向虚线，前置 = 持有+cd）；耗时=施法延迟 delay
    for item, st in landings:
        label = item.name
        if item.delay is not None:
            label += f" ~{item.delay:g}s"
        label += f" cd{item.cd:g}s"
        edges.append(f'  W_ingame -. "{label}" .-> {_state_node(reg, st)}')

    lines.extend(sorted(set(edges)))

    # 图例
    lines.append("  subgraph LG[图例]")
    lines.append("    direction TB")
    lines.append('    lg_r1["锚点/区域"] -->|"移动事实：走法+耗时（单向）"| lg_r2["锚点"]')
    lines.append('    lg_w1["锚点"] -. "作业轨迹：点位顺序（不用于寻路）" .-> lg_w2["锚点"]')
    lines.append('    lg_t1{{"传送圈/枢纽锚点"}} <-->|"传送圈：耗时"| lg_t2["锚点"]')
    lines.append('    lg_t3{{"单向传送边"}} -. "右键传送（有前置）" .-> lg_t4["锚点"]')
    lines.append('    lg_h1{{"枢纽"}} -. "枢纽边：可达整片区域" .-> lg_h2(["ingame.*"])')
    lines.append('    lg_i1(["ingame.*"]) -. "物品边：名+耗时+cd（单向）" .-> lg_i2["锚点"]')
    lines.append('    lg_s1(["层级"]) -->|"会话边：进/退游戏（单向）"| lg_s2["锚点"]')
    lines.append("  end")
    return "\n".join(lines) + "\n"


def main(argv: Optional[list] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    out_path = None
    if argv[:1] == ["-o"]:
        if len(argv) != 2:
            print("用法：route_graph [-o <输出文件>]", file=sys.stderr)
            return 2
        out_path = argv[1]
    elif argv:
        print("用法：route_graph [-o <输出文件>]", file=sys.stderr)
        return 2
    try:
        reg = EntityRegistry.load_all()
    except EntityRegistryError as e:
        print(f"实体注册表全量校验失败，无法生成路线图：{e}", file=sys.stderr)
        return 1
    text = render_mermaid(reg)
    if out_path:
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"已写出 {out_path}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
