"""确定性计划执行层。"""

from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Tuple

from GameBot.config import get_task_view, resolve_bind_cfg
from GameBot.runner.business.war3 import War3Business
from GameBot.runner.business.war3.jiubing2 import EntityRegistry, GameUI, SceneNavigator
from GameBot.runner.planning.jiubing2.abilities import FishingCastOnceAbility, MovementAbility, UseItemAbility
from GameBot.utils import logger

from .abilities import AbilityRegistry
from .model import (
    RESULT_FAILURE,
    RESULT_UNCERTAIN,
    CandidatePlan,
    Goal,
    PlanStep,
    RuntimeState,
    StateStore,
    apply_execution_result,
    cooldown_state_keys,
    semantic_position_satisfies,
    semantic_position_value,
)
from .planner import DeterministicPlanner
from .review import inventory_keys_from_cfg
from .validator import validate_plan


@dataclass(frozen=True)
class StepExecutionRecord:
    index: int
    capability: str
    status: str
    message: str = ""


@dataclass(frozen=True)
class PlanExecutionReport:
    status: str
    completed_steps: int = 0
    reason: str = ""
    missing: Tuple[str, ...] = ()
    records: Tuple[StepExecutionRecord, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class PreparedFishingPlan:
    """钓鱼规划窗口无关准备结果：同一轮执行共享 facts 与候选计划。"""

    plan: CandidatePlan
    facts: object


class PlanExecutionLoop:
    """逐步执行候选计划；不拥有窗口生命周期，便于离线 mock 测试。"""

    def __init__(
        self,
        facts,
        state: RuntimeState,
        handlers: Dict[str, object],
        stop_event=None,
        progress_callback: Optional[Callable[[str], None]] = None,
        min_state_confidence: float = 0.75,
        startup_trace=None,
    ):
        self.facts = facts
        self.state = state
        self.handlers = handlers
        self.stop_event = stop_event
        self.progress_callback = progress_callback or (lambda text: None)
        self.min_state_confidence = float(min_state_confidence)
        self.startup_trace = startup_trace
        self._first_action_logged = False

    def execute(self, plan: CandidatePlan) -> PlanExecutionReport:
        records = []
        for step in plan.steps:
            if self.stop_event is not None and self.stop_event.is_set():
                return self._report("stopped", records, "停止键已触发")
            if self._goal_reached(plan.goal):
                return self._report("completed", records, "目标已达成")

            missing = self.missing_step_requires(step)
            if missing:
                return self._report(
                    "paused",
                    records,
                    f"步骤 {step.index} 前置失效，需要重规划或人工处理",
                    tuple(missing),
                )

            handler = self._handler_for(step)
            if handler is None:
                return self._report("failed", records, f"步骤 {step.index} 没有执行适配器: {step.capability}")

            self.progress_callback(f"执行步骤 {step.index}: {step.capability}")
            logger.info(f"执行计划步骤 {step.index}: {step.capability}")
            if not self._first_action_logged:
                self._first_action_logged = True
                if self.startup_trace is not None:
                    self.startup_trace.mark("first_game_action")
                    self.startup_trace.log_summary(logger)
            try:
                result = handler.execute(step, self.state, self.stop_event)
            except Exception as exc:
                return self._report("failed", records, f"步骤 {step.index} 执行异常: {exc}")

            apply_execution_result(self.state, result, step.capability)
            records.append(StepExecutionRecord(step.index, step.capability, result.status, result.message))
            logger.info(f"计划步骤 {step.index} 结果: {result.status} {result.message}")
            if result.status in (RESULT_FAILURE, RESULT_UNCERTAIN):
                return self._report("paused", records, f"步骤 {step.index} 结果{result.status}，需要重规划或人工处理")

        if self._goal_reached(plan.goal):
            return self._report("completed", records, "目标已达成")
        return self._report("incomplete", records, "计划步骤已执行完但目标未达成")

    def _report(self, status: str, records, reason: str, missing=()) -> PlanExecutionReport:
        return PlanExecutionReport(status, len(records), reason, tuple(missing or ()), tuple(records))

    def _goal_reached(self, goal: Goal) -> bool:
        return self.state.progress_value(goal.key) >= int(goal.target)

    def _handler_for(self, step: PlanStep):
        if step.kind == "ability":
            return self.handlers.get(step.capability)
        return self.handlers.get(step.kind)

    def missing_step_requires(self, step: PlanStep) -> list:
        missing = []
        requires = step.requires or {}
        position = requires.get("position") or {}
        if position:
            current = self.state.position.value
            if not current:
                missing.append("position:current")
            elif float(self.state.position.confidence) < self.min_state_confidence:
                missing.append("position:confidence")
            else:
                refs = []
                if position.get("at"):
                    refs.append(position["at"])
                any_of = list(position.get("any_of") or [])
                any_tag = position.get("any_tag")
                try:
                    if position.get("at"):
                        if not self.facts.covers(position["at"], current):
                            missing.append(f"position:{position['at']}")
                    elif any_of or any_tag:
                        matched = semantic_position_satisfies(current, position)
                        matched = bool(matched or (any_of and any(self.facts.covers(ref, current) for ref in any_of)))
                        matched = bool(matched or (any_tag and self.facts.position_has_tag(current, str(any_tag))))
                        if not matched:
                            missing.extend(f"position:{ref}" for ref in any_of)
                            if any_tag:
                                missing.append(f"position_tag:{any_tag}")
                except Exception as exc:
                    missing.append(f"position:invalid:{exc}")
        for item_key, required in (requires.get("items") or {}).items():
            if self.state.inventory_count(item_key) < int(required):
                missing.append(f"item:{item_key}")
                continue
            cd_group = ""
            try:
                cd_group = self.facts.items.item(item_key).cd_group or ""
            except Exception:
                pass
            if any(self.state.cooldown_remaining(key) > 0 for key in cooldown_state_keys(item_key, cd_group)):
                missing.append(f"cooldown:{item_key}")
        return missing


class FishingPlanningTask:
    """钓鱼规划模式执行任务：统一窗口生命周期并调度计划执行循环。"""

    def __init__(
        self,
        cfg: dict,
        task_name: str = "war3.jiubing2.tasks.others.fishing_planning",
        stop_event=None,
        progress_callback=None,
        dm=None,
        ocr_client=None,
        state_store: Optional[StateStore] = None,
        instance_key: str = "",
        player_key: str = "",
        initial_position: str = "",
        initial_position_tag: str = "",
        startup_trace=None,
    ):
        if dm is None:
            from GameBot.runner.driver import create_dm_client

            dm = create_dm_client()
        self.startup_trace = startup_trace
        self._mark_startup("dm_bridge_ready")
        self.cfg = cfg
        self.task_name = task_name
        self.dm = dm
        self._stop_event = stop_event
        self._progress_callback = progress_callback or (lambda text: None)
        self.ocr_client = ocr_client
        self.war3_cfg = cfg.get("war3", {})
        self.hero_cfg = cfg.get("hero", {})
        self.task_view = get_task_view(cfg, task_name)
        self.war3 = War3Business(self.dm, self.war3_cfg)
        self.war3.target_player = self.task_view.get("target_player", "")
        self.war3.task_name = task_name
        self.planning_cfg = cfg.get("war3", {}).get("jiubing2", {}).get("planning") or {}
        self.execution_cfg = self.planning_cfg.get("execution") or {}
        self.initial_position = str(initial_position or "")
        self.initial_position_tag = str(initial_position_tag or "").strip()
        self.state_store = state_store or StateStore()
        player = player_key or self.task_view.get("target_player") or "single"
        instance = instance_key or task_name
        self.state = self.state_store.for_instance(player, instance)

    def _mark_startup(self, name: str) -> None:
        if self.startup_trace is not None:
            self.startup_trace.mark(name)

    def build_state(self) -> RuntimeState:
        if self.initial_position:
            self.state.set_position(self.initial_position, source="user", confidence=1.0)
        elif self.initial_position_tag:
            self.state.set_position(semantic_position_value(self.initial_position_tag), source="user", confidence=1.0)
        elif not self.state.position.value:
            initial = self.execution_cfg.get("initial_position")
            if initial:
                self.state.set_position(initial, source="user", confidence=1.0)
        for key in inventory_keys_from_cfg(self.cfg):
            if self.state.inventory_count(key) <= 0:
                self.state.set_inventory(key, 1, source="user", confidence=1.0)
        return self.state

    def build_plan(self, facts=None) -> CandidatePlan:
        execution_goal = self.execution_cfg.get("goal")
        if not execution_goal:
            raise ValueError("planning.execution.goal 未配置")
        raw_goal = (self.planning_cfg.get("goals") or {}).get(execution_goal)
        if raw_goal is None:
            raise ValueError(f"规划目标不存在: {execution_goal}")
        if facts is None:
            facts = EntityRegistry.load_all()
            self._mark_startup("facts_ready")
        abilities = AbilityRegistry.from_config(self.planning_cfg, facts)
        goal = Goal.from_config(execution_goal, raw_goal)
        state = self.build_state()
        plan = DeterministicPlanner().plan(goal, facts, state, abilities)
        validation = validate_plan(plan, abilities, facts)
        if not validation.valid:
            raise ValueError("候选计划校验失败: " + "; ".join(validation.errors))
        self._mark_startup("plan_ready")
        return plan

    def prepare(self) -> PreparedFishingPlan:
        """执行窗口无关准备：加载世界模型并生成候选计划，供 countdown 后复用。"""
        facts = EntityRegistry.load_all()
        self._mark_startup("facts_ready")
        plan = self.build_plan(facts=facts)
        return PreparedFishingPlan(plan=plan, facts=facts)

    def _prewarm_ocr(self, plan, handlers):
        """仅当计划用到的能力声明关键 OCR 依赖（needs_ocr）时预热引擎。

        OCR 客户端内部已懒初始化（首次调用才加载模型），无条件预热会让
        不用 OCR 的计划白付数秒模型加载时间。
        """
        if self.ocr_client is None:
            return
        used_keys = {(s.capability if s.kind == "ability" else s.kind) for s in plan.steps}
        if not any(getattr(handlers.get(k), "needs_ocr", False) for k in used_keys):
            logger.info("计划未涉及关键 OCR 能力，跳过预热（首次按需调用时懒加载）")
            return
        if hasattr(self.ocr_client, "load_chest"):
            self.ocr_client.load_chest = False
        if hasattr(self.ocr_client, "load_combat"):
            self.ocr_client.load_combat = False
        if hasattr(self.ocr_client, "start"):
            self.ocr_client.start()
        logger.info("OCR 预热完成")

    def _build_handlers(self, facts):
        game_ui = GameUI(self.dm, self.war3_cfg, self.hero_cfg, self.cfg, self.war3)
        navigator = SceneNavigator(self.dm, self.war3_cfg, self.hero_cfg, self.cfg, self.war3, game_ui)
        fishing = FishingCastOnceAbility.from_context(
            self.cfg,
            task_name=self.task_name,
            dm=self.dm,
            stop_event=self._stop_event,
            progress_callback=self._progress_callback,
        )
        return {
            "fishing_cast_once": fishing,
            "move_edge": MovementAbility(self.war3, facts),
            "use_item": UseItemAbility(navigator, self.hero_cfg, facts.items),
        }

    def run(self, prepared: Optional[PreparedFishingPlan] = None) -> PlanExecutionReport:
        if prepared is None:
            prepared = self.prepare()
        plan = prepared.plan
        facts = prepared.facts
        hwnd = self.war3.prepare_game_window()
        if not hwnd:
            raise RuntimeError("未找到 war3 窗口，钓鱼规划模式无法启动")
        self._mark_startup("prepare_window_done")
        with self.dm.bind_window(hwnd, bind_cfg=resolve_bind_cfg(self.war3_cfg)):
            self._mark_startup("bind_enter")
            handlers = self._build_handlers(facts)
            self._prewarm_ocr(plan, handlers)
            # 移动/物品指令都要求英雄处于选中状态。若首步是旅行物品，UseItemAbility
            # 内部已会确保选中；且传送前居中视角对落点后的移动没有帮助，跳过冗余 F1×2。
            # 其他首步（尤其是直接移动）仍保持启动时 center_hero 的兼容语义。
            if not plan.steps or plan.steps[0].kind != "use_item":
                self.war3.center_hero()
            else:
                logger.info("首步为旅行物品，跳过冗余 center_hero（物品执行器内部会确保英雄选中）")
            loop = PlanExecutionLoop(
                facts,
                self.state,
                handlers,
                stop_event=self._stop_event,
                progress_callback=self._progress_callback,
                min_state_confidence=self.execution_cfg.get("min_state_confidence", 0.75),
                startup_trace=self.startup_trace,
            )
            report = loop.execute(plan)
        logger.info(f"钓鱼规划执行结束: {report.status}，{report.reason}")
        return report
