"""多原子任务执行路线组合。

个人成就类编排任务在自身配置中显式声明 `route_segments`：每个片段引用一条
执行路线，并声明这条路线会影响哪些原子任务。运行层只按配置顺序组合这些片段，
不在脚本中硬编码个人成就使用哪几条路线。组合规则：

- 一个路线片段只走一次，片段内 `tasks` 可映射多个共享怪物刷新的原子任务；
- 后接其他路线时，去掉前一路线的最终返程点，避免中途回 NPC；
- 相邻路线交界点坐标相同时去重，但保留被去重点上的运行标记；
- 路线点可用 `first_kill = true` 标记第一个杀怪点；组合层将其展开为
  运行层消费的 `interval_start = [任务key, ...]`。映射到同一片段的任务即使
  本轮未执行，也会一起记录间隔计时，因为这些任务共享同一批怪物刷新。
"""

from __future__ import annotations

import copy


def _same_position(first: dict, second: dict) -> bool:
    """两个路线点是否指向同一位置。"""
    return first.get("coords") == second.get("coords") and first.get("mini_coords") == second.get("mini_coords")


def _merge_interval_marker(target: dict, source: dict) -> None:
    """把被去重路线点上的间隔计时标记合并到保留点。"""
    keys = source.get("interval_start") or []
    if not keys:
        return
    existing = target.setdefault("interval_start", [])
    for key in keys:
        if key not in existing:
            existing.append(key)
    if source.get("first_kill"):
        target["first_kill"] = True


def _validate_segment(segment: dict, index: int) -> tuple[str, list[str], list]:
    """校验并提取单个路线片段。"""
    if not isinstance(segment, dict):
        raise ValueError(f"route_segments[{index}] 必须是配置对象")
    route_id = segment.get("route")
    tasks = segment.get("tasks")
    points = segment.get("points")
    if not isinstance(route_id, str) or not route_id:
        raise ValueError(f"route_segments[{index}] 缺少 route 引用")
    if not isinstance(tasks, list) or not tasks or not all(isinstance(key, str) and key for key in tasks):
        raise ValueError(f"route_segments[{index}] 的 tasks 必须是非空任务 key 列表")
    if not isinstance(points, list) or not points:
        raise ValueError(f"route_segments[{index}] 缺少注入后的 points；请检查 route 引用")
    return route_id, tasks, points


def compose_atomic_route_points(route_segments: list, active_keys: list) -> list:
    """按编排配置显式声明的路线片段组合本轮杀怪路线。

    :param route_segments: 编排任务 `route_segments` 配置；每项含 route、tasks、points，
        数组顺序就是路线执行顺序
    :param active_keys: 本轮需要执行杀怪路线的原子任务 key（新接取或未完成继续执行）
    :return: 组合后的路线点列表（深拷贝，可安全附加编排层运行标记）
    """
    active = set(active_keys or [])
    selected: list[tuple[str, list[str], list]] = []
    seen_routes: set[str] = set()

    for index, segment in enumerate(route_segments or []):
        route_id, tasks, points = _validate_segment(segment, index)
        if route_id in seen_routes:
            raise ValueError(f"route_segments 中路线 '{route_id}' 重复")
        seen_routes.add(route_id)
        if any(key in active for key in tasks):
            selected.append((route_id, tasks, points))

    composed: list[dict] = []
    for index, (_route_id, tasks, source_points) in enumerate(selected):
        points = copy.deepcopy(source_points)

        # 路线实体的 first_kill 是第一个杀怪点；展开为本片段映射任务的 interval_start
        for point in points:
            if point.get("first_kill"):
                point["interval_start"] = list(tasks)

        # 除最后一个选中路片段外，去掉最终返程点；否则会在路线之间多回一次 NPC
        if index < len(selected) - 1 and points:
            points = points[:-1]
        # 交界点相同（坐标与小地图坐标一致）时只保留前一路线的点，
        # 保留先出现路线的 time/walk_mode，同时合并被去重点的运行标记
        if composed and points and _same_position(composed[-1], points[0]):
            _merge_interval_marker(composed[-1], points[0])
            points = points[1:]
        composed.extend(points)

    return composed
