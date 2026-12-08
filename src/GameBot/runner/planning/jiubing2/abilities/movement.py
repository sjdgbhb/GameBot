"""移动能力适配器：在既有绑定上下文执行规划生成的导航边。"""

from GameBot.runner.planning.abilities import AtomicAbility
from GameBot.runner.planning.model import RESULT_FAILURE, RESULT_SUCCESS, ExecutionResult, Observation


class MovementAbility(AtomicAbility):
    """执行 route/teleport 导航边；窗口生命周期由执行层负责。"""

    def __init__(self, war3, registry):
        self.war3 = war3
        self.registry = registry

    def execute(self, step, state=None, stop_event=None) -> ExecutionResult:
        edge_kind = step.params.get("edge_kind")
        ref = step.params.get("edge_ref")
        try:
            if edge_kind == "route":
                route = self.registry.route(ref)
                self.war3.walk_points(route.points, stop_event)
            elif edge_kind == "teleport":
                point = self.registry.teleport_point(ref)
                if point.get("trigger") == "walk":
                    self.war3.interruptible_wait(point.get("time", 3), stop_event)
                else:
                    self.war3.go_through_teleport(point, stop_event)
            else:
                return ExecutionResult(RESULT_FAILURE, message=f"移动能力不支持导航边类型 {edge_kind!r}")
        except Exception as exc:
            return ExecutionResult(RESULT_FAILURE, message=f"移动边 {ref} 执行失败: {exc}")

        observations = []
        if step.params.get("to"):
            observations.append(Observation("position", "position", step.params["to"]))
        return ExecutionResult(RESULT_SUCCESS, tuple(observations), f"移动边 {ref} 执行完成")
