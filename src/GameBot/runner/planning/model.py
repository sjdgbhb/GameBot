"""确定性规划的纯数据模型。

本模块只放 dataclass 与状态记账逻辑，不导入 dm/pywin32，也不触碰窗口、
截图或输入注入；因此可以在离线单测和 CLI 审阅中安全实例化。
"""

import time
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

SOURCE_LEDGER = "ledger"
SOURCE_MEASURED = "measured"
SOURCE_USER = "user"

RESULT_SUCCESS = "success"
RESULT_FAILURE = "failure"
RESULT_UNCERTAIN = "uncertain"

RISK_NORMAL = "normal"
RISK_HIGH = "high"
RISK_NEVER = "never"


@dataclass(frozen=True)
class Goal:
    """声明式目标。首期只实现 type=count。"""

    key: str
    type: str
    target: int
    params: dict = field(default_factory=dict)

    @classmethod
    def from_config(cls, key: str, raw: dict) -> "Goal":
        return cls(
            key=str(raw.get("key", key)),
            type=str(raw.get("type", "")),
            target=int(raw.get("target", 0)),
            params=dict(raw.get("params") or {}),
        )


@dataclass(frozen=True)
class FactRef:
    """对世界事实/锚点/物品的显式引用。"""

    kind: str
    ref: str
    required: bool = True


@dataclass(frozen=True)
class Capability:
    """能力契约：前置、效果、代价与风险均为声明式数据。"""

    key: str
    kind: str
    requires: dict = field(default_factory=dict)
    effects: dict = field(default_factory=dict)
    cost: dict = field(default_factory=dict)
    risk: str = RISK_NORMAL
    description: str = ""

    @property
    def cost_time(self) -> float:
        value = self.cost.get("time", 0) if isinstance(self.cost, dict) else 0
        return float(value or 0)

    def progress_effect(self, progress_key: str) -> int:
        progress = self.effects.get("progress") if isinstance(self.effects, dict) else None
        if not isinstance(progress, dict) or progress.get("key") != progress_key:
            return 0
        return int(progress.get("amount", 0) or 0)


@dataclass
class StateValue:
    """带出处与可信度的状态值。"""

    value: object
    source: str = SOURCE_LEDGER
    confidence: float = 1.0
    updated_at: float = field(default_factory=time.time)

    def degrade(self, factor: float = 0.5) -> None:
        self.confidence = max(0.0, min(1.0, self.confidence * factor))
        self.updated_at = time.time()


def cooldown_state_keys(item_key: str, cd_group: str = "") -> tuple:
    """物品冷却记账键：共享冷却组与物品 key 都检查，写入时优先使用组键。"""

    keys = []
    if cd_group:
        keys.append(str(cd_group))
    keys.append(str(item_key))
    return tuple(dict.fromkeys(keys))


SEMANTIC_POSITION_PREFIX = "tag:"


def semantic_position_value(tag: str) -> str:
    """语义化位置事实值：用户只知道位置类型，不知道具体锚点 id。"""

    tag = str(tag or "").strip()
    if not tag:
        raise ValueError("语义位置标签不能为空")
    return SEMANTIC_POSITION_PREFIX + tag


def semantic_position_tag(value) -> str:
    """从状态值中取出语义位置标签；普通锚点状态返回空串。"""

    text = str(value or "")
    return text[len(SEMANTIC_POSITION_PREFIX) :] if text.startswith(SEMANTIC_POSITION_PREFIX) else ""


def semantic_position_satisfies(value, position_requires: dict) -> bool:
    """语义化位置是否满足 `requires.position.any_tag`。

    该机制只匹配语义标签前置，不把“在某类位置”扩张解释成某个具体锚点；
    因此 `at/any_of` 精确位置前置仍必须由具体锚点状态满足。
    """

    tag = semantic_position_tag(value)
    required_tag = str((position_requires or {}).get("any_tag") or "")
    return bool(tag and required_tag and tag == required_tag)


def instance_namespace(target_player: str, target_instance: str) -> str:
    """多开状态命名空间：目标玩家 + 目标实例。"""

    player = str(target_player or "").strip()
    instance = str(target_instance or "").strip()
    if not player or not instance:
        raise ValueError("target_player 与 target_instance 都必须非空")
    return f"{player}:{instance}"


@dataclass
class RuntimeState:
    """单个实例的运行时记账状态。

    inventory/cooldown/progress/failures 的值都是 StateValue；冷却值语义为
    ready_at（秒级时间戳）。position.value 使用 EntityRegistry 的字符串状态。
    """

    namespace: str
    position: StateValue = field(default_factory=lambda: StateValue(None, SOURCE_USER, 0.0))
    inventory: Dict[str, StateValue] = field(default_factory=dict)
    cooldowns: Dict[str, StateValue] = field(default_factory=dict)
    progress: Dict[str, StateValue] = field(default_factory=dict)
    failures: Dict[str, StateValue] = field(default_factory=dict)

    @classmethod
    def for_instance(cls, target_player: str, target_instance: str) -> "RuntimeState":
        return cls(namespace=instance_namespace(target_player, target_instance))

    def set_position(self, value, source: str = SOURCE_LEDGER, confidence: float = 1.0) -> None:
        self.position = StateValue(value, source, confidence)

    def set_inventory(self, item_key: str, count: int, source: str = SOURCE_LEDGER, confidence: float = 1.0) -> None:
        self.inventory[item_key] = StateValue(int(count), source, confidence)

    def inventory_count(self, item_key: str) -> int:
        entry = self.inventory.get(item_key)
        return int(entry.value or 0) if entry is not None else 0

    def set_cooldown(
        self, cooldown_key: str, ready_at: float, source: str = SOURCE_LEDGER, confidence: float = 1.0
    ) -> None:
        self.cooldowns[cooldown_key] = StateValue(float(ready_at), source, confidence)

    def cooldown_remaining(self, cooldown_key: str, now: Optional[float] = None) -> float:
        entry = self.cooldowns.get(cooldown_key)
        if entry is None:
            return 0.0
        current = time.time() if now is None else now
        return max(0.0, float(entry.value or 0) - current)

    def set_progress(self, key: str, value: int, source: str = SOURCE_LEDGER, confidence: float = 1.0) -> None:
        self.progress[key] = StateValue(int(value), source, confidence)

    def progress_value(self, key: str) -> int:
        entry = self.progress.get(key)
        return int(entry.value or 0) if entry is not None else 0

    def add_progress(self, key: str, amount: int, source: str = SOURCE_LEDGER, confidence: float = 1.0) -> None:
        self.set_progress(key, self.progress_value(key) + int(amount), source, confidence)

    def add_failure(self, key: str, amount: int = 1, source: str = SOURCE_LEDGER, confidence: float = 1.0) -> None:
        entry = self.failures.get(key)
        current = int(entry.value or 0) if entry is not None else 0
        self.failures[key] = StateValue(current + int(amount), source, confidence)


@dataclass
class StateStore:
    """按多开实例命名空间隔离 RuntimeState。"""

    states: Dict[str, RuntimeState] = field(default_factory=dict)

    def for_instance(self, target_player: str, target_instance: str) -> RuntimeState:
        namespace = instance_namespace(target_player, target_instance)
        if namespace not in self.states:
            self.states[namespace] = RuntimeState(namespace=namespace)
        return self.states[namespace]


@dataclass(frozen=True)
class Observation:
    """能力执行后的结构化观测。"""

    type: str
    key: str
    value: object
    confidence: float = 1.0


@dataclass(frozen=True)
class ExecutionResult:
    """能力统一执行结果：success/failure/uncertain + observations。"""

    status: str
    observations: Tuple[Observation, ...] = ()
    message: str = ""


def apply_execution_result(state: RuntimeState, result: ExecutionResult, capability_key: str = "") -> RuntimeState:
    """按统一执行结果更新记账状态。

    不确定结果不假定精确位置效果成立，并降低当前位置可信度；失败按能力 key
    增加失败次数。观测值仍按自身类型入账，由调用方决定是否信任低置信值。
    """

    if result.status == RESULT_FAILURE:
        state.add_failure(capability_key or "unknown")
    if result.status == RESULT_UNCERTAIN:
        state.position.degrade(0.5)

    for obs in result.observations:
        if obs.type == "progress":
            state.add_progress(obs.key, int(obs.value), SOURCE_MEASURED, obs.confidence)
        elif obs.type == "position":
            state.set_position(obs.value, SOURCE_MEASURED, obs.confidence)
        elif obs.type == "inventory_delta":
            item_key = obs.key
            state.set_inventory(
                item_key, state.inventory_count(item_key) + int(obs.value), SOURCE_MEASURED, obs.confidence
            )
        elif obs.type == "inventory":
            state.set_inventory(obs.key, int(obs.value), SOURCE_MEASURED, obs.confidence)
        elif obs.type == "cooldown":
            state.set_cooldown(obs.key, float(obs.value), SOURCE_MEASURED, obs.confidence)
        elif obs.type == "failure":
            state.add_failure(obs.key, int(obs.value), SOURCE_MEASURED, obs.confidence)
    return state


@dataclass(frozen=True)
class PlanStep:
    """候选计划步骤。kind 区分 move/use_item/ability 等执行适配器。"""

    index: int
    kind: str
    capability: str
    params: dict = field(default_factory=dict)
    requires: dict = field(default_factory=dict)
    cost: float = 0.0
    risk: str = RISK_NORMAL


@dataclass(frozen=True)
class PlanningDiagnostic:
    message: str
    missing: Tuple[str, ...] = ()
    severity: str = "error"


@dataclass(frozen=True)
class CandidatePlan:
    """离线可审阅候选计划。"""

    goal: Goal
    steps: Tuple[PlanStep, ...]
    total_cost: float = 0.0
    explanations: Tuple[dict, ...] = ()
    diagnostics: Tuple[PlanningDiagnostic, ...] = ()

    @property
    def max_risk(self) -> str:
        if any(step.risk == RISK_NEVER for step in self.steps):
            return RISK_NEVER
        if any(step.risk == RISK_HIGH for step in self.steps):
            return RISK_HIGH
        return RISK_NORMAL
