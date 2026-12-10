"""确定性规划器。"""

from typing import Optional

from .abilities import AbilityRegistry
from .model import (
    CandidatePlan,
    Goal,
    PlanningDiagnostic,
    PlanStep,
    RuntimeState,
    cooldown_state_keys,
    semantic_position_satisfies,
)


class PlanningError(ValueError):
    """规划失败，携带结构化诊断。"""

    def __init__(self, message: str, diagnostics=None):
        super().__init__(message)
        self.diagnostics = tuple(diagnostics or ())


class Planner:
    """可替换规划器接口。"""

    def plan(
        self, goal: Goal, facts, state: RuntimeState, abilities: AbilityRegistry
    ) -> CandidatePlan:  # pragma: no cover
        raise NotImplementedError


class DeterministicPlanner(Planner):
    """首期受限算法：次数型目标 + 前置补齐 + 代价择优。"""

    def plan(self, goal: Goal, facts, state: RuntimeState, abilities: AbilityRegistry) -> CandidatePlan:
        if goal.type != "count":
            return self._fail(goal, f"目标 {goal.key} 类型 {goal.type!r} 暂不支持，首期仅支持 count")
        candidates = abilities.find_progress_abilities(goal.key)
        if not candidates:
            return self._fail(goal, f"缺少可推进目标 {goal.key} 的已注册能力", missing=(f"capability:{goal.key}",))

        diagnostics = []
        comparisons = []
        best = None
        for ability in candidates:
            missing = self._missing_items(ability.requires, state, facts)
            if missing:
                diagnostics.append(PlanningDiagnostic(f"能力 {ability.key} 物品前置不满足", tuple(missing)))
                continue
            position_requires = ability.requires.get("position") or {}
            has_position_requirement = bool(
                position_requires.get("at") or position_requires.get("any_of") or position_requires.get("any_tag")
            )
            required_positions = self._required_positions(ability.requires, facts)
            positions = self._filter_goal_positions(goal, required_positions)
            if has_position_requirement and not positions:
                diagnostics.append(
                    PlanningDiagnostic(
                        f"目标 {goal.key} 的可用位置不包含能力 {ability.key} 要求的任何位置",
                        tuple(f"position:{ref}" for ref in required_positions),
                    )
                )
                continue
            if not positions:
                built = self._build_for_position(goal, ability, None, [], 0.0, state)
                comparisons.append(
                    {"capability": ability.key, "position": None, "movement_cost": 0.0, "total_cost": built.total_cost}
                )
                if best is None or built.total_cost < best.total_cost:
                    best = built
                continue
            for position in positions:
                try:
                    path_edges, movement_cost = self._movement_to(position, facts, state, position_requires)
                except Exception as exc:
                    diagnostics.append(
                        PlanningDiagnostic(
                            f"能力 {ability.key} 无法补齐位置 {position}: {exc}", (f"position:{position}",)
                        )
                    )
                    continue
                built = self._build_for_position(goal, ability, position, path_edges, movement_cost, state)
                comparisons.append(
                    {
                        "capability": ability.key,
                        "position": position,
                        "movement_cost": movement_cost,
                        "ability_cost": built.total_cost - movement_cost,
                        "total_cost": built.total_cost,
                    }
                )
                if best is None or built.total_cost < best.total_cost:
                    best = built

        if best is None:
            all_missing = []
            for diagnostic in diagnostics:
                all_missing.extend(diagnostic.missing)
            return self._fail(
                goal,
                "无可行候选计划",
                diagnostics or (PlanningDiagnostic("无可用能力方案", tuple(all_missing))),
                tuple(all_missing),
            )

        explanations = [
            {
                "type": "capability_selection",
                "goal": goal.key,
                "selected": self._selected_capability(best),
                "comparisons": comparisons,
                "reason": "选择总代价最低且前置可补齐的能力/位置组合",
            }
        ]
        return CandidatePlan(
            goal=goal,
            steps=best.steps,
            total_cost=best.total_cost,
            explanations=tuple(explanations),
            diagnostics=tuple(diagnostics),
        )

    @staticmethod
    def _fail(goal: Goal, message: str, diagnostics=None, missing=()):
        diagnostics = tuple(diagnostics or (PlanningDiagnostic(message, tuple(missing)),))
        raise PlanningError(message, diagnostics)

    @staticmethod
    def _required_positions(requires: dict, facts=None) -> list:
        position = requires.get("position") or {}
        refs = []
        if position.get("at"):
            refs.append(position["at"])
        refs.extend(position.get("any_of") or [])
        if position.get("any_tag") and facts is not None:
            refs.extend(facts.position_refs_with_tag(str(position["any_tag"])))
        return list(dict.fromkeys(str(ref) for ref in refs))

    @staticmethod
    def _filter_goal_positions(goal: Goal, positions: list) -> list:
        """按目标显式 spots 白名单限定可用位置；未声明时不额外限制。"""

        spots = [str(ref) for ref in ((goal.params or {}).get("spots") or [])]
        if not spots:
            return positions
        allowed = set(spots)
        return [position for position in positions if position in allowed]

    @staticmethod
    def _missing_items(requires: dict, state: RuntimeState, facts=None) -> list:
        missing = []
        for item_key, required in (requires.get("items") or {}).items():
            if state.inventory_count(item_key) < int(required):
                missing.append(f"item:{item_key}")
                continue
            cd_group = ""
            if facts is not None:
                try:
                    cd_group = facts.items.item(item_key).cd_group or ""
                except Exception:
                    cd_group = ""
            if any(state.cooldown_remaining(key) > 0 for key in cooldown_state_keys(item_key, cd_group)):
                missing.append(f"cooldown:{item_key}")
        return missing

    @staticmethod
    def _movement_to(position: str, facts, state: RuntimeState, position_requires: Optional[dict] = None):
        current = state.position.value
        if not current:
            raise PlanningError(
                "当前位置未知，无法规划移动前置", (PlanningDiagnostic("当前位置未知", ("position:current",)),)
            )
        if semantic_position_satisfies(current, position_requires or {}):
            return [], 0.0
        if facts.covers(position, current):
            return [], 0.0
        allowed_items = []
        for key, entry in state.inventory.items():
            if int(entry.value or 0) <= 0:
                continue
            cd_group = ""
            try:
                cd_group = facts.items.item(key).cd_group or ""
            except Exception:
                pass
            if all(state.cooldown_remaining(cd_key) <= 0 for cd_key in cooldown_state_keys(key, cd_group)):
                allowed_items.append(key)
        path = facts.find_path(current, position, allowed_items=allowed_items)
        return list(path.edges), float(path.time)

    def _build_for_position(
        self, goal: Goal, ability, position: Optional[str], edges: list, movement_cost: float, state: RuntimeState
    ):
        steps = []
        index = 1
        for edge in edges:
            kind = "use_item" if edge.kind == "item" else "move_edge"
            capability = f"{kind}:{edge.ref}"
            steps.append(
                PlanStep(
                    index=index,
                    kind=kind,
                    capability=capability,
                    params={"edge_ref": edge.ref, "from": str(edge.from_), "to": str(edge.to), "edge_kind": edge.kind},
                    requires={"position": {"at": str(edge.from_)}},
                    cost=float(edge.time),
                    risk="normal",
                )
            )
            index += 1

        remaining = max(0, int(goal.target) - state.progress_value(goal.key))
        effect_amount = ability.progress_effect(goal.key)
        repetitions = 0
        if effect_amount > 0:
            repetitions = (remaining + effect_amount - 1) // effect_amount
        for _ in range(repetitions):
            steps.append(
                PlanStep(
                    index=index,
                    kind="ability",
                    capability=ability.key,
                    params=dict(ability.effects.get("params") or {}),
                    requires=dict(ability.requires),
                    cost=ability.cost_time,
                    risk=ability.risk,
                )
            )
            index += 1
        total_cost = movement_cost + repetitions * ability.cost_time
        return CandidatePlan(goal=goal, steps=tuple(steps), total_cost=total_cost)

    @staticmethod
    def _selected_capability(plan: CandidatePlan) -> Optional[str]:
        for step in plan.steps:
            if step.kind == "ability":
                return step.capability
        return None
