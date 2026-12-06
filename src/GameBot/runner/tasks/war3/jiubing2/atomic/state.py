"""原子任务公共状态与 -rw 任务弹窗检查。

状态语义：
- 已接取但未确认提交：``in_progress=True``；后续轮次继续完成，不放弃重接；
- 任务目标已完成但提交未确认：``objective_complete=True``；后续只补提交，不重走杀怪路线；
- ``interval_start_at`` 在到达路线第一个杀怪点时记录，用于任务执行间隔判断。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Optional

from GameBot.utils import logger


@dataclass
class AtomicTaskState:
    """单个原子任务跨轮次保持的运行状态。"""

    in_progress: bool = False
    objective_complete: bool = False
    interval_start_at: Optional[float] = None

    def mark_accepted(self, objective_complete: bool = False) -> None:
        self.in_progress = True
        self.objective_complete = objective_complete

    def mark_unsubmitted(self, objective_complete: bool) -> None:
        self.in_progress = True
        self.objective_complete = objective_complete

    def mark_submitted(self) -> None:
        self.in_progress = False
        self.objective_complete = False


class TaskPopupInspector:
    """-rw 任务弹窗查询器。

    弹窗中每个未提交任务占一行；提交成功后该任务行消失。查询结果按任务名匹配，
    状态分为 absent（已提交或未接取）、active（进行中）、complete（目标完成但未提交）。
    """

    def __init__(self, dm, war3, full_cfg: dict, war3_cfg: dict, stop_event=None):
        self.dm = dm
        self.war3 = war3
        self.full_cfg = full_cfg
        self.war3_cfg = war3_cfg
        self.stop_event = stop_event

    def query_lines(self, hwnd: int) -> Optional[list[str]]:
        """发送 -rw 查询任务弹窗，返回任务行文本；弹窗未打开或 OCR 失败返回 None。"""
        jiubing2 = self.full_cfg.get("war3", {}).get("jiubing2", {})
        popup_cfg = jiubing2.get("task_popup", {})
        command_cfg = jiubing2.get("command", {})

        self.war3.send_msg(command_cfg.get("task_query", "-rw"), stop_event=self.stop_event)
        time.sleep(popup_cfg.get("open_wait_time", 0.5))

        area_coords = popup_cfg.get("area_coords", [600, 200, 1300, 600])
        ocr_cfg = {"area_coords": area_coords}
        lines = self.war3.ocr_lines(hwnd, ocr_cfg)

        window_kw = popup_cfg.get("window_keyword", "任务")
        close_kw = popup_cfg.get("close_keyword", "关闭")

        task_lines = []
        close_coords = None
        popup_seen = False
        for i, line in enumerate(lines):
            text = line.get("text", "")
            if window_kw in text or close_kw in text:
                popup_seen = True
            if i == 0 and window_kw in text:
                continue
            if close_kw in text:
                close_coords = (
                    area_coords[0] + int(line.get("x_center", 0)),
                    area_coords[1] + int(line.get("y_center", 0)),
                )
                continue
            task_lines.append(text)

        # 点击可能未命中、弹窗也可能晚于首次 OCR 才弹出，须复检并重试关闭
        gt = self.war3_cfg.get("general_time", 0.3)
        for _ in range(3):
            self.close_popup(close_coords)
            time.sleep(gt)
            is_open, retry_coords = self.popup_state(hwnd, ocr_cfg, area_coords, window_kw, close_kw)
            if retry_coords is not None:
                close_coords = retry_coords
            if not is_open:
                break
        else:
            logger.warning("任务弹窗可能未关闭")

        if not lines:
            logger.warning("弹窗区域 OCR 未识别到任何文字（弹窗可能未弹出）")
            return None
        if not popup_seen:
            logger.warning("弹窗区域未识别到标题或关闭按钮，按弹窗未打开处理")
            return None
        return task_lines

    def popup_state(self, hwnd: int, ocr_cfg: dict, area_coords: list, window_kw: str, close_kw: str) -> tuple:
        """检测任务弹窗状态，返回 (是否打开, "关闭"按钮客户区坐标或 None)。"""
        lines = self.war3.ocr_lines(hwnd, ocr_cfg)
        is_open = False
        close_coords = None
        for line in lines:
            text = line.get("text", "")
            if close_kw in text:
                close_coords = (
                    area_coords[0] + int(line.get("x_center", 0)),
                    area_coords[1] + int(line.get("y_center", 0)),
                )
                is_open = True
            elif window_kw in text:
                is_open = True
        return is_open, close_coords

    def close_popup(self, close_coords: tuple = None) -> None:
        """关闭任务弹窗：优先点击 OCR 识别到的"关闭"按钮，兜底按 Escape。"""
        gt = self.war3_cfg.get("general_time", 0.3)
        if close_coords is not None and close_coords[0] > 0 and close_coords[1] > 0:
            self.dm.move_to(*close_coords)
            time.sleep(gt)
            self.dm.left_click()
            time.sleep(gt)
        else:
            self.dm.key_press_char("Escape")
            time.sleep(gt)

    def status_for(self, task_lines: list[str], task_label: str) -> str:
        """按任务名匹配弹窗行，返回 absent / active / complete。"""
        popup_cfg = self.full_cfg.get("war3", {}).get("jiubing2", {}).get("task_popup", {})
        complete_kw = self._compact(popup_cfg.get("complete_keyword", "已完成"))
        label = self._compact(task_label)
        for text in task_lines or []:
            compact = self._compact(text)
            if label and label in compact:
                return "complete" if complete_kw and complete_kw in compact else "active"
        return "absent"

    def progress_for(self, task_lines: list[str], task_label: str) -> Optional[tuple[int, int]]:
        """从匹配任务行提取 `当前/目标` 数量进度；未显示数量时返回 None。"""
        label = self._compact(task_label)
        for text in task_lines or []:
            if label and label in self._compact(text):
                match = re.search(r"(\d+)\s*/\s*(\d+)", text)
                if match:
                    return int(match.group(1)), int(match.group(2))
                return None
        return None

    def _compact(self, text: str) -> str:
        """规范化并去除空白，降低 OCR 空白噪声对任务名匹配的影响。"""
        return "".join(self.war3._normalize_ocr(text or "").split())
