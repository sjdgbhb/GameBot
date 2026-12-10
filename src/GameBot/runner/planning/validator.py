"""候选计划校验器。"""

from dataclasses import dataclass

from .abilities import AbilityRegistry
from .model import RISK_NEVER, CandidatePlan


@dataclass(frozen=True)
class PlanValidationResult:
    valid: bool
    errors: tuple = ()
    missing: tuple = ()
    risk: str = "normal"


class PlanValidator:
    """执行前静态校验：契约引用、事实完整性与风险边界。"""

    def validate(self, plan: CandidatePlan, abilities: AbilityRegistry, facts=None) -> PlanValidationResult:
        errors = []
        missing = []
        for step in plan.steps:
            if step.risk == RISK_NEVER:
                errors.append(f"步骤 {step.index} 命中永不执行风险: {step.capability}")
            if step.kind == "ability":
                try:
                    ability = abilities.get(step.capability)
                except Exception as exc:
                    errors.append(f"步骤 {step.index} 引用未注册能力 {step.capability}: {exc}")
                    continue
                self._check_requires(step, step.requires or ability.requires, facts, errors, missing)
            else:
                self._check_requires(step, step.requires, facts, errors, missing)
        return PlanValidationResult(
            valid=not errors and not missing, errors=tuple(errors), missing=tuple(missing), risk=plan.max_risk
        )

    @staticmethod
    def _check_requires(step, requires: dict, facts, errors: list, missing: list) -> None:
        position = (requires or {}).get("position") or {}
        refs = []
        if position.get("at"):
            refs.append(position["at"])
        refs.extend(position.get("any_of") or [])
        if facts is not None and position.get("any_tag"):
            tag_refs = facts.position_refs_with_tag(str(position["any_tag"]))
            if not tag_refs:
                missing.append(f"步骤 {step.index} 位置标签 {position['any_tag']!r} 无效或缺失")
            refs.extend(tag_refs)
        refs = list(dict.fromkeys(str(ref) for ref in refs))
        if facts is not None:
            for ref in refs:
                try:
                    state = facts.parse_state(ref)
                    if state.kind == "anchor":
                        anchor = facts.anchor(state)
                        if anchor.coords is None and anchor.mini_coords is None:
                            missing.append(f"步骤 {step.index} 位置 {ref} 缺少坐标事实")
                except Exception as exc:
                    missing.append(f"步骤 {step.index} 位置 {ref} 无效或缺失: {exc}")
        for item_key in (requires or {}).get("items") or {}:
            if facts is not None:
                try:
                    facts.items.item(item_key)
                except Exception as exc:
                    missing.append(f"步骤 {step.index} 物品 {item_key} 无效或缺失: {exc}")


def validate_plan(plan: CandidatePlan, abilities: AbilityRegistry, facts=None) -> PlanValidationResult:
    return PlanValidator().validate(plan, abilities, facts)
