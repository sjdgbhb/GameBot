"""使用物品能力适配器。"""

import time

from GameBot.runner.business.war3.jiubing2.combat_helper import get_inventory_hotkey
from GameBot.runner.planning.abilities import AtomicAbility
from GameBot.runner.planning.model import (
    RESULT_FAILURE,
    RESULT_SUCCESS,
    ExecutionResult,
    Observation,
    cooldown_state_keys,
)


class UseItemAbility(AtomicAbility):
    """在既有绑定上下文使用旅行物品，并在执行前复核背包/冷却/快捷键。"""

    def __init__(self, navigator, hero_cfg: dict, item_table):
        self.navigator = navigator
        self.hero_cfg = hero_cfg
        self.items = item_table

    def missing_preconditions(self, item_key: str, state) -> list:
        missing = []
        try:
            item = self.items.item(item_key)
        except Exception:
            return [f"item_ref:{item_key}"]
        if state is not None:
            if state.inventory_count(item_key) < 1:
                missing.append(f"item:{item_key}")
            elif any(state.cooldown_remaining(key) > 0 for key in cooldown_state_keys(item_key, item.cd_group or "")):
                missing.append(f"cooldown:{item_key}")
        if not get_inventory_hotkey(self.hero_cfg, item.id):
            missing.append(f"hotkey:{item_key}")
        return missing

    def execute(self, step, state=None, stop_event=None) -> ExecutionResult:
        item_key = step.params.get("edge_ref") or step.params.get("item")
        missing = self.missing_preconditions(item_key, state)
        if missing:
            return ExecutionResult(RESULT_FAILURE, message=f"物品前置不满足: {', '.join(missing)}")
        try:
            item = self.items.item(item_key)
            self.navigator.use_travel_item(item_key, stop_event)
        except Exception as exc:
            return ExecutionResult(RESULT_FAILURE, message=f"使用物品 {item_key} 失败: {exc}")

        observations = []
        if step.params.get("to"):
            observations.append(Observation("position", "position", step.params["to"]))
        if item.cd:
            cooldown_key = cooldown_state_keys(item_key, item.cd_group or "")[0]
            observations.append(Observation("cooldown", cooldown_key, time.time() + float(item.cd)))
        return ExecutionResult(RESULT_SUCCESS, tuple(observations), f"物品 {item_key} 使用完成")
