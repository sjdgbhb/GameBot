from __future__ import annotations

import time
from abc import ABC
from typing import TYPE_CHECKING

from GameBot.inference import get_inference_client
from GameBot.runner.driver.wgc_capture import WgcCapture
from GameBot.utils.debug_trace import trace

if TYPE_CHECKING:
    from GameBot.runner.driver.base import DmClientBase as DmClient


class Base(ABC):
    def __init__(self, dm: DmClient):
        self.dm = dm

    def sleep(self, seconds: float):
        """统一休眠，可在此处加入全局暂停检查逻辑"""
        time.sleep(seconds)

    def is_dm_valid(self) -> bool:
        """检查大漠对象是否可用（如 Ver 方法）"""
        return self.dm.version != ""

    def _grab_ocr_image(self, hwnd: int, bbox: tuple, persistent: bool):
        """抓取 OCR 图像；persistent=False 时使用临时会话并在推理前释放。"""
        cap = WgcCapture.for_hwnd(hwnd) if persistent else WgcCapture.acquire(hwnd)
        try:
            return cap.grab_client_rgb(bbox)
        finally:
            if not persistent:
                cap.release()

    def ocr_lines(self, hwnd: int, ocr_cfg: dict, merge_lines: bool = True, *, persistent: bool = True) -> list:
        """WGC 截图 → OCR 逐行识别，返回行列表。

        :param hwnd: 目标窗口句柄
        :param ocr_cfg: 含 area_coords [x1,y1,x2,y2]（客户区坐标）
        :param merge_lines: False 时保持每个 OCR 框独立（网格布局）
        :param persistent: True 复用常驻 WGC 会话；False 用临时会话，适合一次性扫描
        """
        x1, y1, x2, y2 = ocr_cfg["area_coords"]
        trace(f"biz.ocr_lines.before_capture hwnd={hwnd} area={(x1, y1, x2, y2)} persistent={persistent}")
        img = self._grab_ocr_image(hwnd, (x1, y1, x2, y2), persistent)
        trace(f"biz.ocr_lines.before_infer hwnd={hwnd} img_shape={img.shape}")
        lines = get_inference_client(load_chest=False, load_combat=False).ocr_lines_from_array(
            img, merge_lines=merge_lines
        )
        trace(f"biz.ocr_lines.after_infer hwnd={hwnd} lines={len(lines)}")
        return lines

    def ocr_text(self, hwnd: int, ocr_cfg: dict, *, persistent: bool = True) -> str:
        """WGC 截图 → OCR 识别，返回文本。"""
        x1, y1, x2, y2 = ocr_cfg["area_coords"]
        trace(f"biz.ocr_text.before_capture hwnd={hwnd} area={(x1, y1, x2, y2)} persistent={persistent}")
        img = self._grab_ocr_image(hwnd, (x1, y1, x2, y2), persistent)
        trace(f"biz.ocr_text.before_infer hwnd={hwnd} img_shape={img.shape}")
        text = get_inference_client(load_chest=False, load_combat=False).ocr_from_array(img)
        trace(f"biz.ocr_text.after_infer hwnd={hwnd} text_len={len(text)}")
        return text


class BasePlatform(Base):
    pass


class BaseGame(Base):
    pass
