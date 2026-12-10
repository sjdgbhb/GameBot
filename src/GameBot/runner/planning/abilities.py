"""能力注册表与能力执行接口边界。"""

from typing import Dict, Iterable, Optional

from .model import RISK_HIGH, RISK_NORMAL, Capability


class AbilityRegistryError(ValueError):
    """能力契约非法。"""


class AbilityInterface:
    """能力执行接口。

    实现类只接收执行层已建立的上下文并执行局内动作；窗口认领、dm 客户端创建、
    绑定、浮窗与停止键生命周期都属于执行层，不属于能力。
    """

    # 关键路径是否依赖 OCR：True 时执行层在计划启动前预热 OCR 引擎，
    # 避免首次调用的模型加载延迟落入时序敏感段。
    # 非关键用法（结果附加观测、可降级跳过）必须保持 False——
    # OCR 客户端内部已懒初始化，按需调用即可，不值得为它预热全计划。
    needs_ocr = False

    def execute(self, step=None, state=None, stop_event=None):  # pragma: no cover - 抽象边界
        raise NotImplementedError


class AtomicAbility(AbilityInterface):
    """原子能力：一次不可再拆分的局内动作。"""


class CoarseAbility(AbilityInterface):
    """粗粒度能力：内部可封装既有任务流程，但仍不拥有窗口生命周期。"""


_VALID_KINDS = {"atomic", "coarse"}
_VALID_RISKS = {RISK_NORMAL, RISK_HIGH, "never"}


class AbilityRegistry:
    """从 planning.capabilities 配置构建的能力注册表。"""

    def __init__(self, abilities: Iterable[Capability]):
        self.abilities: Dict[str, Capability] = {}
        for ability in abilities:
            if ability.key in self.abilities:
                raise AbilityRegistryError(f"能力重复: {ability.key}")
            self.abilities[ability.key] = ability

    @classmethod
    def from_config(cls, planning_cfg: dict, entity_registry: Optional[object] = None) -> "AbilityRegistry":
        raw_map = (planning_cfg or {}).get("capabilities") or {}
        if not isinstance(raw_map, dict):
            raise AbilityRegistryError("planning.capabilities 必须是表")
        abilities = []
        errors = []
        for key, raw in raw_map.items():
            try:
                abilities.append(cls._parse_capability(str(key), raw, entity_registry))
            except AbilityRegistryError as exc:
                errors.append(str(exc))
        if errors:
            raise AbilityRegistryError("能力注册表校验失败：\n" + "\n".join(f"- {err}" for err in errors))
        return cls(abilities)

    @staticmethod
    def _require_mapping(raw: dict, key: str, ability_key: str) -> dict:
        value = raw.get(key)
        if not isinstance(value, dict) or not value:
            raise AbilityRegistryError(f"能力 {ability_key} 缺少非空 {key} 表")
        return value

    @classmethod
    def _parse_capability(cls, key: str, raw: dict, entity_registry: Optional[object]) -> Capability:
        if not isinstance(raw, dict):
            raise AbilityRegistryError(f"能力 {key} 必须是表")
        kind = raw.get("kind")
        if kind not in _VALID_KINDS:
            raise AbilityRegistryError(f"能力 {key} 的 kind 必须是 atomic/coarse")
        requires = cls._require_mapping(raw, "requires", key)
        effects = cls._require_mapping(raw, "effects", key)
        cost = cls._require_mapping(raw, "cost", key)
        risk = raw.get("risk")
        if risk not in _VALID_RISKS:
            raise AbilityRegistryError(f"能力 {key} 的 risk 必须是 normal/high/never")

        cls._validate_position_requires(key, requires, entity_registry)
        cls._validate_item_requires(key, requires, entity_registry)
        progress = effects.get("progress")
        if not isinstance(progress, dict) or not progress.get("key") or int(progress.get("amount", 0) or 0) == 0:
            raise AbilityRegistryError(f"能力 {key} 的 effects.progress 必须包含 key 与非零 amount")
        time_cost = cost.get("time")
        if not isinstance(time_cost, (int, float)) or isinstance(time_cost, bool) or time_cost < 0:
            raise AbilityRegistryError(f"能力 {key} 的 cost.time 必须是非负数值")

        return Capability(
            key=key,
            kind=kind,
            requires=dict(requires),
            effects=dict(effects),
            cost=dict(cost),
            risk=risk,
            description=str(raw.get("description", "")),
        )

    @staticmethod
    def _position_refs(requires: dict) -> list:
        position = requires.get("position")
        if not isinstance(position, dict):
            return []
        refs = []
        if position.get("at"):
            refs.append(position["at"])
        refs.extend(position.get("any_of") or [])
        return [str(ref) for ref in refs]

    @staticmethod
    def _position_tags(requires: dict) -> list:
        position = requires.get("position")
        if not isinstance(position, dict) or not position.get("any_tag"):
            return []
        return [str(position["any_tag"])]

    @classmethod
    def _validate_position_requires(cls, key: str, requires: dict, entity_registry: Optional[object]) -> None:
        refs = cls._position_refs(requires)
        for ref in refs:
            if entity_registry is not None:
                try:
                    entity_registry.parse_state(ref)
                except Exception as exc:
                    raise AbilityRegistryError(f"能力 {key} 引用不存在的位置 {ref}: {exc}") from exc
        for tag in cls._position_tags(requires):
            if entity_registry is not None and not entity_registry.position_refs_with_tag(tag):
                raise AbilityRegistryError(f"能力 {key} 引用不存在的位置标签 {tag!r}")

    @staticmethod
    def _validate_item_requires(key: str, requires: dict, entity_registry: Optional[object]) -> None:
        items = requires.get("items") or {}
        if not isinstance(items, dict):
            raise AbilityRegistryError(f"能力 {key} 的 requires.items 必须是表")
        for item_key, count in items.items():
            if not isinstance(count, int) or isinstance(count, bool) or count < 1:
                raise AbilityRegistryError(f"能力 {key} 对物品 {item_key} 的数量必须是正整数")
            if entity_registry is not None:
                try:
                    entity_registry.items.item(str(item_key))
                except Exception as exc:
                    raise AbilityRegistryError(f"能力 {key} 引用不存在的物品 {item_key}: {exc}") from exc

    def get(self, key: str) -> Capability:
        try:
            return self.abilities[key]
        except KeyError as exc:
            raise AbilityRegistryError(f"未注册能力: {key}") from exc

    def find_progress_abilities(self, progress_key: str) -> list:
        return [ability for ability in self.abilities.values() if ability.progress_effect(progress_key) != 0]

    def __iter__(self):
        return iter(self.abilities.values())

    def __len__(self):
        return len(self.abilities)
