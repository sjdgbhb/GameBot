"""任务配置 schema 的轻量校验规则。

共享配置字段的 canonical 形态见 openspec/changes/normalize-task-config-schema；
本模块只负责加载期必须尽早拦截的结构与类型错误，不替代各任务的业务级校验。
ConfigCore 与 `python -m GameBot.config lint` 共用这里的规则，避免两份定义漂移。
"""

from __future__ import annotations

from GameBot.config.system.derive import get_task_view

TASKS_ROOT = "war3.jiubing2.tasks"

# 已删除或已搬迁、runner 不再消费的旧字段。
_LEGACY_DIRECT_KEYS = {
    "task_times": "[this.loop] count",
    "max_times": "[this.loop] count",
    "games": "[this.loop] count",
    "loop_interval_time": "[this.loop] interval",
    "fishing_interval_time": "[this.loop] interval",
    "npc_walk_mode": "[this.approach] walk_mode",
    "npc_walk_time": "[this.approach] walk_time",
    "combat_mode": "路线点 actions",
    "hero_skills": "路线点 actions",
    "atomic_tasks": "[this.orchestration] atomic_tasks",
    "route_segments": "[this.orchestration] route_segments",
    "enable_blackstone": "[this.orchestration.blackstone] enabled",
    "enable_forest": "[this.orchestration.forest] enabled",
    "enable_reputation": "[this.orchestration.reputation] enabled",
    "enable_fishing": "[this.orchestration.fishing] enabled",
    "blackstone": "[this.orchestration.blackstone]",
    "forest": "[this.orchestration.forest]",
}


# 基础九兵任务的配置文件名/节点名（任务命名空间下的叶子）。
def is_task_config_name(config_name: str) -> bool:
    """判断依赖闭包中的配置名是否属于九兵任务命名空间。"""
    return config_name.startswith(TASKS_ROOT + ".")


def _legacy_field_errors(view: dict, display_path: str) -> list[str]:
    errors = []
    for key, replacement in _LEGACY_DIRECT_KEYS.items():
        if key in view:
            errors.append(f"{display_path}.{key}: 旧字段已删除，请改用 {replacement}")
    patrol = view.get("patrol")
    if isinstance(patrol, dict) and "rounds" in patrol:
        errors.append(f"{display_path}.patrol.rounds: 旧字段已删除，请改用 [this.loop] count")
    return errors


def _type_errors(view: dict, display_path: str) -> list[str]:
    errors = []

    loop = view.get("loop")
    if loop is not None:
        if not isinstance(loop, dict):
            errors.append(f"{display_path}.loop: 必须是表")
        else:
            count = loop.get("count")
            if count is not None and (not isinstance(count, int) or isinstance(count, bool) or count < 0):
                errors.append(f"{display_path}.loop.count: 必须是非负整数")
            interval = loop.get("interval")
            if interval is not None and (
                not isinstance(interval, (int, float)) or isinstance(interval, bool) or interval < 0
            ):
                errors.append(f"{display_path}.loop.interval: 必须是非负数值")

    approach = view.get("approach")
    if approach is not None:
        if not isinstance(approach, dict):
            errors.append(f"{display_path}.approach: 必须是表")
        else:
            walk_mode = approach.get("walk_mode")
            if walk_mode is not None and (
                not isinstance(walk_mode, int) or isinstance(walk_mode, bool) or walk_mode not in (0, 1, 2)
            ):
                errors.append(f"{display_path}.approach.walk_mode: 必须是 0/1/2 之一")
            walk_time = approach.get("walk_time")
            if walk_time is not None and (
                not isinstance(walk_time, (int, float)) or isinstance(walk_time, bool) or walk_time < 0
            ):
                errors.append(f"{display_path}.approach.walk_time: 必须是非负数值")

    orchestration = view.get("orchestration")
    if orchestration is not None and not isinstance(orchestration, dict):
        errors.append(f"{display_path}.orchestration: 必须是表")
    elif isinstance(orchestration, dict):
        for key in ("atomic_tasks", "route_segments"):
            value = orchestration.get(key)
            if value is not None and not isinstance(value, list):
                errors.append(f"{display_path}.orchestration.{key}: 必须是数组")
        for key in ("blackstone", "forest", "reputation", "fishing"):
            value = orchestration.get(key)
            if value is not None and not isinstance(value, dict):
                errors.append(f"{display_path}.orchestration.{key}: 必须是表")

    return errors


def validate_task_view(view: dict, display_path: str = "war3.jiubing2.tasks") -> list[str]:
    """校验一个任务的 extends 链合并视图，返回错误列表。"""
    if not isinstance(view, dict):
        return [f"{display_path}: 任务节点必须是表"]

    errors = _legacy_field_errors(view, display_path)
    errors.extend(_type_errors(view, display_path))

    name = view.get("name")
    if not isinstance(name, str) or not name.strip():
        errors.append(f"{display_path}.name: 基础任务必须提供非空中文显示名")
    description = view.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append(f"{display_path}.description: 基础任务必须提供非空说明")

    return errors


def validate_task_closure(config: dict, task_names: list[str]) -> list[str]:
    """校验依赖闭包中列出的任务节点。

    task_names 必须只包含九兵任务配置名；每项均按 get_task_view 的链合并结果校验，
    因此变体可继承基础任务的 name/description。
    """
    errors = []
    for config_name in dict.fromkeys(task_names):
        display_path = config_name
        view = get_task_view(config, config_name)
        errors.extend(validate_task_view(view, display_path))
    return errors
