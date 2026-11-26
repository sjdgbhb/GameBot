from __future__ import annotations

from typing import TYPE_CHECKING

from ..base import BasePlatform
from .hall_manager import HallManagerMixin
from .join_room import JoinRoomMixin
from .multi_instance import MultiInstanceMixin
from .room_manager import RoomManagerMixin

if TYPE_CHECKING:
    from GameBot.runner.driver.base import DmClientBase as DmClient


class KKBusiness(BasePlatform, RoomManagerMixin, HallManagerMixin, MultiInstanceMixin, JoinRoomMixin):
    """KK 平台业务逻辑。"""

    def __init__(self, dm: DmClient, kk_cfg: dict) -> None:
        """
        :param dm: DmClient
        :param kk_cfg: kk 平台配置段（由任务脚本从 load_task 闭包注入）
        """
        super().__init__(dm)
        self.dm = dm
        self.kk_cfg = kk_cfg
        # 多开认领：目标玩家名与本账号 KK 进程 PID（认领/注册表链路读写）
        self.target_player = ""
        self._kk_pid = 0
        self.task_name = ""

    def ocr_kk_lines(self, hwnd: int, ocr_cfg: dict, merge_lines: bool = True) -> list:
        """OCR KK 窗口区域，返回逐行结果（WGC 截图，无需绑定）。

        KK OCR 多为一次性扫描/低频操作；使用临时 WGC 会话，避免枚举多个候选时
        积累并发常驻会话（Win10 20H2 上 windows_capture 对并发/瞬态窗口敏感）。
        """
        return self.ocr_lines(hwnd, ocr_cfg, merge_lines=merge_lines, persistent=False)


__all__ = ["KKBusiness"]
