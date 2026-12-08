"""九种兵器2 钓鱼原子能力。"""

import time

from GameBot.runner.planning.abilities import AtomicAbility
from GameBot.runner.planning.model import RESULT_FAILURE, RESULT_SUCCESS, RESULT_UNCERTAIN, ExecutionResult, Observation
from GameBot.runner.tasks.war3.jiubing2.others.fishing import FishingTask
from GameBot.utils import logger


class FishingCastOnceAbility(AtomicAbility):
    """单次完整抛竿/等待/收竿/结果观测。

    能力只在已建立的 war3 绑定上下文内执行；dm、停止事件和业务对象均由执行层注入，
    不认领窗口、不创建 dm、不管理浮窗。
    """

    key = "fishing_cast_once"

    def __init__(self, fishing_task: FishingTask, ocr_client=None):
        self.task = fishing_task
        self.dm = fishing_task.dm
        self.ocr_client = ocr_client

    @classmethod
    def from_context(cls, cfg: dict, task_name: str, dm, stop_event=None, progress_callback=None, ocr_client=None):
        if dm is None:
            raise ValueError("fishing_cast_once 必须由执行层注入已创建的 dm 客户端")
        task = FishingTask(cfg, task_name=task_name, stop_event=stop_event, progress_callback=progress_callback, dm=dm)
        return cls(task, ocr_client=ocr_client)

    def _ocr_success_text(self) -> str:
        if self.ocr_client is None or not self.task._ocr_bbox:
            return ""
        try:
            frame = self.dm.grab_rgb(*self.task._ocr_bbox)
            return self.ocr_client.ocr_from_array(frame) or ""
        except Exception as exc:
            logger.debug(f"钓鱼结果 OCR 观测失败: {exc}")
            return ""

    def execute(self, step=None, state=None, stop_event=None) -> ExecutionResult:
        """执行一次抛竿。收竿键已按下即完成次数型目标推进；OCR 文本只作附加观测。"""
        cd_wait = self.task._next_cast_at - time.perf_counter()
        if cd_wait > 0:
            self.task._interruptible_wait(cd_wait)
        try:
            self.task._cast_rod()
            retracted = self.task._wait_and_retract()
        except Exception as exc:
            return ExecutionResult(
                RESULT_UNCERTAIN,
                (Observation("failure", self.key, 1, 0.5),),
                f"单次钓鱼执行异常: {exc}",
            )

        if not retracted:
            return ExecutionResult(
                RESULT_FAILURE,
                (Observation("failure", self.key, 1),),
                "未检测到中钩或未执行收竿",
            )

        observations = [Observation("progress", "fishing.cast", 1)]
        text = self._ocr_success_text()
        if text:
            observations.append(Observation("text", "fishing.prompt_text", text))
        return ExecutionResult(RESULT_SUCCESS, tuple(observations), "完成一次抛竿收竿")
