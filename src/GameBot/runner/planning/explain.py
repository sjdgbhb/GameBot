"""规划与执行解释日志。"""

import time
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExplainLog:
    """结构化解释日志：保留机器可读事件，同时可渲染为审阅文本。"""

    events: list = field(default_factory=list)

    def record(self, event_type: str, **fields) -> dict:
        event = {"type": event_type, "time": time.time(), **fields}
        self.events.append(event)
        return event

    def capability_selected(self, capability: str, reason: str, comparisons=None):
        return self.record(
            "capability_selected", capability=capability, reason=reason, comparisons=list(comparisons or [])
        )

    def missing(self, message: str, missing=None):
        return self.record("missing", message=message, missing=list(missing or []))

    def step_started(self, index: int, capability: str):
        return self.record("step_started", step=index, capability=capability)

    def step_finished(self, index: int, capability: str, status: str, message: str = ""):
        return self.record("step_finished", step=index, capability=capability, status=status, message=message)

    def stopped(self, reason: str, step: Optional[int] = None):
        return self.record("execution_stopped", reason=reason, step=step)

    def render_text(self) -> str:
        lines = []
        for event in self.events:
            kind = event.get("type")
            if kind == "capability_selected":
                lines.append(f"选择能力 {event.get('capability')}: {event.get('reason')}")
                for row in event.get("comparisons") or []:
                    lines.append(
                        "  候选 {capability} @ {position}: 移动 {movement_cost}s / 总计 {total_cost}s".format(
                            capability=row.get("capability"),
                            position=row.get("position") or "<当前位置>",
                            movement_cost=row.get("movement_cost", 0),
                            total_cost=row.get("total_cost", 0),
                        )
                    )
            elif kind == "missing":
                lines.append(f"缺项: {event.get('message')} ({', '.join(event.get('missing') or [])})")
            elif kind == "execution_stopped":
                lines.append(f"停止: {event.get('reason')}")
            else:
                lines.append(str(event))
        return "\n".join(lines)


def explain_plan(plan) -> ExplainLog:
    """从候选计划内嵌 explanations 构造审阅日志。"""
    log = ExplainLog()
    for event in plan.explanations:
        if event.get("type") == "capability_selection":
            log.capability_selected(event.get("selected", ""), event.get("reason", ""), event.get("comparisons") or [])
        else:
            log.events.append(dict(event))
    for diagnostic in plan.diagnostics:
        log.missing(diagnostic.message, diagnostic.missing)
    return log
