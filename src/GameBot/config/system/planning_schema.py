"""规划配置 YAML 的轻量 schema 校验。

校验对象是合并配置中的 `war3.jiubing2.planning` 节点。这里只做加载期结构与
引用校验；规划器运行期仍会按当前状态重新判断前置是否满足。
"""

from __future__ import annotations

from pathlib import Path

from .yaml_io import load_yaml


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _items_by_key(cfg: dict) -> set:
    items = cfg.get("war3", {}).get("jiubing2", {}).get("items") or []
    return {item.get("key") for item in items if isinstance(item, dict) and item.get("key")}


def _factory_anchor_refs() -> set:
    """读取出厂 scenes/*.yaml 的锚点目录。

    规划配置是全局事实引用，不能要求每个任务闭包都继承全部场景；因此加载期
    schema 除当前闭包外，还对出厂场景目录做引用存在性校验。
    """
    scenes_dir = Path(__file__).parent.parent / "data" / "war3" / "jiubing2" / "scenes"
    refs = set()
    if not scenes_dir.is_dir():
        return refs
    for path in scenes_dir.glob("*.yaml"):
        try:
            raw = load_yaml(path)
        except Exception:
            continue
        anchors = (raw.get("this") or {}).get("anchors") or {}
        for anchor_id in anchors:
            refs.add(f"{path.stem}.{anchor_id}")
        refs.add(f"{path.stem}.*")
    return refs


def _factory_anchor_tags() -> set:
    """读取出厂 scenes/*.yaml 中声明过的锚点 tags。"""

    scenes_dir = Path(__file__).parent.parent / "data" / "war3" / "jiubing2" / "scenes"
    tags = set()
    if not scenes_dir.is_dir():
        return tags
    for path in scenes_dir.glob("*.yaml"):
        try:
            raw = load_yaml(path)
        except Exception:
            continue
        anchors = (raw.get("this") or {}).get("anchors") or {}
        for anchor_cfg in anchors.values():
            if isinstance(anchor_cfg, dict):
                tags.update(str(tag) for tag in (anchor_cfg.get("tags") or []))
    return tags


def _position_tag_exists(cfg: dict, tag: str, factory_tags: set) -> bool:
    if not isinstance(tag, str) or not tag:
        return False
    scenes = cfg.get("war3", {}).get("jiubing2", {}).get("scenes") or {}
    for scene in scenes.values():
        if not isinstance(scene, dict):
            continue
        for anchor_cfg in (scene.get("anchors") or {}).values():
            if isinstance(anchor_cfg, dict) and tag in (anchor_cfg.get("tags") or []):
                return True
    return tag in factory_tags


def _position_exists(cfg: dict, ref: str, factory_refs: set) -> bool:
    """按配置闭包/出厂场景目录检查 `<场景>.<锚点>` / `<场景>.*` / `<层级>` 位置引用。"""
    if not isinstance(ref, str) or not ref:
        return False
    j2 = cfg.get("war3", {}).get("jiubing2", {})
    scenes = j2.get("scenes") or {}
    layers = j2.get("layers") or {}
    if "." not in ref:
        return ref in layers or ref in scenes
    scene_id, anchor_id = ref.split(".", 1)
    scene = scenes.get(scene_id)
    if isinstance(scene, dict):
        if anchor_id == "*":
            return True
        if anchor_id in (scene.get("anchors") or {}):
            return True
    return ref in factory_refs


def _position_refs(raw: dict) -> list:
    refs = []
    if not isinstance(raw, dict):
        return refs
    if raw.get("at"):
        refs.append(raw["at"])
    for ref in raw.get("any_of") or []:
        refs.append(ref)
    return refs


def validate_planning_config(cfg: dict) -> list:
    """校验规划配置，返回错误列表（空列表表示通过）。"""
    planning = cfg.get("war3", {}).get("jiubing2", {}).get("planning")
    if planning is None:
        return []
    prefix = "war3.jiubing2.planning"
    if not isinstance(planning, dict):
        return [f"{prefix}: 必须是表"]

    errors = []
    item_keys = _items_by_key(cfg)
    factory_refs = _factory_anchor_refs()
    factory_tags = _factory_anchor_tags()
    capabilities = planning.get("capabilities") or {}
    goals = planning.get("goals") or {}
    rules = planning.get("rules") or {}

    if not isinstance(capabilities, dict):
        errors.append(f"{prefix}.capabilities: 必须是表")
        capabilities = {}
    if not isinstance(goals, dict):
        errors.append(f"{prefix}.goals: 必须是表")
        goals = {}
    if not isinstance(rules, dict):
        errors.append(f"{prefix}.rules: 必须是表")
        rules = {}

    for goal_name, raw in goals.items():
        path = f"{prefix}.goals.{goal_name}"
        if not isinstance(raw, dict):
            errors.append(f"{path}: 必须是表")
            continue
        if raw.get("type") != "count":
            errors.append(f"{path}.type: 首期仅支持 count")
        if not isinstance(raw.get("key"), str) or not raw.get("key"):
            errors.append(f"{path}.key: 必须是非空进度 key")
        target = raw.get("target")
        if not isinstance(target, int) or isinstance(target, bool) or target < 1:
            errors.append(f"{path}.target: 必须是正整数")
        params = raw.get("params") or {}
        if not isinstance(params, dict):
            errors.append(f"{path}.params: 必须是表")
        else:
            spots = params.get("spots")
            if spots is not None:
                if not isinstance(spots, list) or not spots:
                    errors.append(f"{path}.params.spots: 必须是非空数组")
                else:
                    for ref in spots:
                        if not _position_exists(cfg, ref, factory_refs):
                            errors.append(f"{path}.params.spots: 引用不存在的位置 {ref!r}")

    for cap_key, raw in capabilities.items():
        path = f"{prefix}.capabilities.{cap_key}"
        if not isinstance(raw, dict):
            errors.append(f"{path}: 必须是表")
            continue
        if raw.get("kind") not in ("atomic", "coarse"):
            errors.append(f"{path}.kind: 必须是 atomic/coarse")
        for field in ("requires", "effects", "cost"):
            if not isinstance(raw.get(field), dict) or not raw.get(field):
                errors.append(f"{path}.{field}: 必须是非空表")
        if raw.get("risk") not in ("normal", "high", "never"):
            errors.append(f"{path}.risk: 必须是 normal/high/never")

        requires = raw.get("requires") if isinstance(raw.get("requires"), dict) else {}
        position_requires = requires.get("position") if isinstance(requires.get("position"), dict) else {}
        for ref in _position_refs(position_requires):
            if not _position_exists(cfg, ref, factory_refs):
                errors.append(f"{path}.requires.position: 引用不存在的位置 {ref!r}")
        any_tag = position_requires.get("any_tag")
        if any_tag is not None and not _position_tag_exists(cfg, any_tag, factory_tags):
            errors.append(f"{path}.requires.position.any_tag: 引用不存在的位置标签 {any_tag!r}")
        items = requires.get("items") or {}
        if not isinstance(items, dict):
            errors.append(f"{path}.requires.items: 必须是表")
        else:
            for item_key, count in items.items():
                if item_key not in item_keys:
                    errors.append(f"{path}.requires.items: 引用不存在的物品 {item_key!r}")
                if not isinstance(count, int) or isinstance(count, bool) or count < 1:
                    errors.append(f"{path}.requires.items.{item_key}: 必须是正整数")

        effects = raw.get("effects") if isinstance(raw.get("effects"), dict) else {}
        progress = effects.get("progress")
        if not isinstance(progress, dict) or not progress.get("key"):
            errors.append(f"{path}.effects.progress: 必须包含非空 key")
        elif not isinstance(progress.get("amount"), int) or isinstance(progress.get("amount"), bool) or progress.get("amount") == 0:
            errors.append(f"{path}.effects.progress.amount: 必须是非零整数")

        cost = raw.get("cost") if isinstance(raw.get("cost"), dict) else {}
        if not _is_number(cost.get("time")) or cost.get("time") < 0:
            errors.append(f"{path}.cost.time: 必须是非负数值")

    for rule_key, raw in rules.items():
        path = f"{prefix}.rules.{rule_key}"
        if not isinstance(raw, dict):
            errors.append(f"{path}: 必须是表")
            continue
        if raw.get("type") != "progress_effect":
            errors.append(f"{path}.type: 首期仅支持 progress_effect")
        capability = raw.get("capability")
        if capability not in capabilities:
            errors.append(f"{path}.capability: 引用不存在的能力 {capability!r}")
        if not isinstance(raw.get("key"), str) or not raw.get("key"):
            errors.append(f"{path}.key: 必须是非空进度 key")
        if not isinstance(raw.get("amount"), int) or isinstance(raw.get("amount"), bool) or raw.get("amount") == 0:
            errors.append(f"{path}.amount: 必须是非零整数")

    execution = planning.get("execution") or {}
    if execution and not isinstance(execution, dict):
        errors.append(f"{prefix}.execution: 必须是表")
    elif isinstance(execution, dict):
        goal_ref = execution.get("goal")
        if goal_ref is not None and goal_ref not in goals:
            errors.append(f"{prefix}.execution.goal: 引用不存在的目标 {goal_ref!r}")
        initial = execution.get("initial_position")
        if initial is not None and not _position_exists(cfg, initial, factory_refs):
            errors.append(f"{prefix}.execution.initial_position: 引用不存在的位置 {initial!r}")
        confidence = execution.get("min_state_confidence")
        if confidence is not None and (not _is_number(confidence) or not 0 <= confidence <= 1):
            errors.append(f"{prefix}.execution.min_state_confidence: 必须是 0~1 数值")

    return errors
