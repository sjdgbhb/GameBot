"""任务启动分阶段计时工具。

轻量、无第三方依赖：Web launcher 可通过 ``GAMEBOT_LAUNCH_TS`` 注入 wall-clock
启动零点；直接 CLI 启动时回退到 trace 创建时间。各阶段同时记录 wall-clock 与
单调时钟，日志可直接计算 launch → 首个游戏操作的端到端耗时。
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from typing import Callable, Mapping, Optional


@dataclass(frozen=True)
class StartupStage:
    """单个启动阶段的时间戳。"""

    name: str
    wall_ts: float
    perf_ts: float
    since_launch_wall: float
    since_trace_perf: float


class StartupTrace:
    """线程安全的启动阶段打点器。"""

    def __init__(
        self,
        launch_wall_ts: Optional[float] = None,
        *,
        wall_clock: Callable[[], float] = time.time,
        monotonic_clock: Callable[[], float] = time.perf_counter,
    ):
        self.launch_wall_ts = float(launch_wall_ts if launch_wall_ts is not None else wall_clock())
        self._trace_perf_start = monotonic_clock()
        self._wall_clock = wall_clock
        self._monotonic_clock = monotonic_clock
        self._lock = threading.Lock()
        self._stages: list[StartupStage] = []
        self._stage_names: set[str] = set()

    @classmethod
    def from_env(
        cls, environ: Optional[Mapping[str, str]] = None, env_var: str = "GAMEBOT_LAUNCH_TS"
    ) -> "StartupTrace":
        """从 launcher 注入的环境变量读取 launch 零点；缺失/非法时回退到当前时间。"""
        environ = os.environ if environ is None else environ
        raw = environ.get(env_var)
        try:
            launch_ts = float(raw) if raw else None
        except (TypeError, ValueError):
            launch_ts = None
        return cls(launch_ts)

    def mark(self, name: str) -> StartupStage:
        """记录一个启动阶段；同名阶段只保留第一次，避免重入污染顺序。"""
        if not name:
            raise ValueError("启动阶段名不能为空")
        wall_ts = self._wall_clock()
        perf_ts = self._monotonic_clock()
        stage = StartupStage(
            name=name,
            wall_ts=wall_ts,
            perf_ts=perf_ts,
            since_launch_wall=max(0.0, wall_ts - self.launch_wall_ts),
            since_trace_perf=max(0.0, perf_ts - self._trace_perf_start),
        )
        with self._lock:
            if name not in self._stage_names:
                self._stage_names.add(name)
                self._stages.append(stage)
        return stage

    @property
    def stages(self) -> tuple[StartupStage, ...]:
        with self._lock:
            return tuple(self._stages)

    def stage(self, name: str) -> Optional[StartupStage]:
        with self._lock:
            for stage in self._stages:
                if stage.name == name:
                    return stage
        return None

    def summary(self) -> str:
        """输出按发生顺序排列的阶段 summary，时间为相对 launch 的秒数。"""
        stages = self.stages
        parts = [f"{stage.name}=+{stage.since_launch_wall:.3f}s" for stage in stages]
        now_wall = self._wall_clock()
        parts.append(f"now=+{max(0.0, now_wall - self.launch_wall_ts):.3f}s")
        return "startup summary: " + ", ".join(parts)

    def log_summary(self, log, prefix: str = "") -> None:
        """通过项目 logger 输出一次 summary。"""
        text = self.summary()
        log.info(f"{prefix}{text}" if prefix else text)
