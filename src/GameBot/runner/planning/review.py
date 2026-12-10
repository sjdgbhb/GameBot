"""候选计划离线审阅。"""

import json

from GameBot.config import config
from GameBot.runner.business.war3.jiubing2.entity_registry import EntityRegistry, ItemTable

from .abilities import AbilityRegistry
from .explain import explain_plan
from .model import Goal, RuntimeState
from .planner import DeterministicPlanner, PlanningError
from .validator import validate_plan


def inventory_keys_from_cfg(cfg: dict) -> list:
    """从英雄物品栏推断当前持有物品 key（离线审阅的初始记账状态）。"""
    table = ItemTable.from_cfg(cfg)
    keys = []
    for entry in cfg.get("hero", {}).get("inventory") or []:
        item_id = entry.get("item_id")
        if item_id is None:
            continue
        try:
            keys.append(table.item_by_id(int(item_id)).key)
        except Exception:
            continue
    return keys


def build_review_state(position: str, item_keys, player: str, instance: str) -> RuntimeState:
    state = RuntimeState.for_instance(player, instance)
    state.set_position(position)
    for key in dict.fromkeys(item_keys):
        state.set_inventory(key, 1)
    return state


def generate_plan_review(
    config_name: str, goal_name=None, position: str = "", extra_items=(), player="offline", instance="review"
) -> dict:
    """从真实配置闭包生成候选计划审阅数据；不触碰窗口或 dm_bridge。"""
    cfg = config.load_task(config_name)
    planning = cfg.get("war3", {}).get("jiubing2", {}).get("planning") or {}
    if goal_name is None:
        goal_name = (planning.get("execution") or {}).get("goal")
    if not goal_name:
        raise ValueError("未指定规划目标，且 planning.execution.goal 未配置")
    raw_goal = (planning.get("goals") or {}).get(goal_name)
    if raw_goal is None:
        raise ValueError(f"目标不存在: {goal_name}")

    registry = EntityRegistry.load_all()
    abilities = AbilityRegistry.from_config(planning, registry)
    goal = Goal.from_config(goal_name, raw_goal)
    item_keys = list(dict.fromkeys(inventory_keys_from_cfg(cfg) + list(extra_items or [])))
    state = build_review_state(position, item_keys, player, instance)
    planner = DeterministicPlanner()

    try:
        plan = planner.plan(goal, registry, state, abilities)
    except PlanningError as exc:
        return {
            "ok": False,
            "goal": goal_name,
            "position": position,
            "items": item_keys,
            "diagnostics": [
                {"message": diagnostic.message, "missing": list(diagnostic.missing), "severity": diagnostic.severity}
                for diagnostic in exc.diagnostics
            ],
        }

    validation = validate_plan(plan, abilities, registry)
    return {
        "ok": validation.valid,
        "goal": goal_name,
        "position": position,
        "items": item_keys,
        "total_cost": plan.total_cost,
        "risk": validation.risk,
        "errors": list(validation.errors),
        "missing": list(validation.missing),
        "diagnostics": [
            {"message": diagnostic.message, "missing": list(diagnostic.missing), "severity": diagnostic.severity}
            for diagnostic in plan.diagnostics
        ],
        "explanation": explain_plan(plan).render_text(),
        "steps": [
            {
                "index": step.index,
                "kind": step.kind,
                "capability": step.capability,
                "requires": step.requires,
                "cost": step.cost,
                "risk": step.risk,
                "params": step.params,
            }
            for step in plan.steps
        ],
    }


def render_review_text(review: dict) -> str:
    """渲染人类可读审阅摘要；重复能力步骤压缩展示次数。"""
    lines = [
        f"目标: {review['goal']}",
        f"当前位置: {review['position']}",
        f"持有物品: {', '.join(review.get('items') or []) or '<无>'}",
    ]
    if not review.get("steps"):
        lines.append("候选计划: 无")
    else:
        lines.append(f"总代价: {review.get('total_cost', 0):.1f}s，风险: {review.get('risk', 'normal')}")
        lines.append("步骤:")
        grouped = []
        for step in review["steps"]:
            if grouped and step["kind"] == "ability" and grouped[-1]["capability"] == step["capability"]:
                grouped[-1]["count"] += 1
            else:
                row = dict(step)
                row["count"] = 1
                grouped.append(row)
        for step in grouped:
            suffix = f" × {step['count']}" if step["count"] > 1 else ""
            destination = f" → {step['params'].get('to')}" if step.get("params", {}).get("to") else ""
            lines.append(
                f"  {step['index']}. [{step['kind']}] {step['capability']}{suffix}{destination}，代价 {step['cost']}s，风险 {step['risk']}"
            )
    for row in review.get("diagnostics") or []:
        missing = f"（缺项: {', '.join(row.get('missing') or [])}）" if row.get("missing") else ""
        lines.append(f"诊断: {row.get('message')}{missing}")
    for item in review.get("missing") or []:
        lines.append(f"缺失事实: {item}")
    for item in review.get("errors") or []:
        lines.append(f"校验错误: {item}")
    if review.get("explanation"):
        lines.append("解释:")
        lines.append(review["explanation"])
    return "\n".join(lines)


def render_review(review: dict, as_json: bool = False) -> str:
    if as_json:
        return json.dumps(review, ensure_ascii=False, indent=2)
    return render_review_text(review)
