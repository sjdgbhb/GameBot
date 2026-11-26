"""KK 房间管理 mixin — 从 __init__.py 拆分。

包含 KKBusiness 的房间相关方法：开始游戏、弹窗清理、掉线重连。
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from GameBot.runner.driver.base import DmClientBase as DmClient
from GameBot.config import resolve_bind_cfg
from GameBot.runner.business.claim import self_kk_pid
from GameBot.runner.driver.window import win32_window_info
from GameBot.utils import StopTaskError, logger
from GameBot.utils.debug_trace import trace


def candidate_reject_reason(kk_cfg: dict, hwnd: int, owner_pid: int = 0) -> str:
    """按真实 Win32 状态复核 KK 业务候选窗口；返回空串表示可用。"""
    info = win32_window_info(hwnd)
    if not info.get("exists"):
        return "窗口已销毁"
    if not info.get("visible"):
        return "窗口不可见"
    if info.get("iconic"):
        return "窗口已最小化"
    if info.get("class") != kk_cfg.get("window_class", ""):
        return f"类名不匹配({info.get('class')})"
    window_title = kk_cfg.get("window_title", "")
    if window_title and info.get("title") != window_title:
        return f"标题不匹配({info.get('title')})"
    if owner_pid and info.get("pid") != owner_pid:
        return f"PID不匹配({info.get('pid')})"
    client_size = info.get("client_size")
    min_width, min_height = kk_cfg.get("min_business_window_size", [200, 200])
    if not client_size or client_size[0] < min_width or client_size[1] < min_height:
        return f"客户区尺寸异常({client_size})"
    return ""


def stable_window_candidates(
    kk_cfg: dict, dm: DmClient, candidates: list, owner_pid: int, reject_reason_fn=None
) -> list:
    """过滤瞬态/半销毁 KK 候选窗口。

    KK 房间/大厅切换时 Qt 会短暂创建同类名同标题窗口；对这类窗口启动 WGC
    可能在 windows_capture 原生层直接崩溃。多候选时先短暂等待并二次枚举，
    再用真实 Win32 状态复核，避免把瞬态 hwnd 送入 WGC。
    """
    if not candidates:
        return []
    room_cfg = kk_cfg.get("room", {})
    stable_wait = float(room_cfg.get("candidate_stable_wait", 0.5))
    if len(candidates) > 1 and stable_wait > 0:
        time.sleep(stable_wait)
        window_class = kk_cfg.get("window_class", "")
        window_title = kk_cfg.get("window_title", "")
        second = dm.find_windows(window_class, window_title, owner_pid)
        second_hwnds = {w["hwnd"] for w in second}
        before = len(candidates)
        candidates = [w for w in candidates if w["hwnd"] in second_hwnds]
        if len(candidates) != before:
            trace(f"kk.room.transient_filtered count={before - len(candidates)} wait={stable_wait}")

    if reject_reason_fn is None:
        reject_reason_fn = lambda hwnd: candidate_reject_reason(kk_cfg, hwnd, owner_pid)
    stable = []
    for w in candidates:
        hwnd = w["hwnd"]
        reason = reject_reason_fn(hwnd)
        if reason:
            trace(f"kk.room.candidate_filtered hwnd={hwnd} reason={reason}")
            continue
        stable.append(w)
    trace(f"kk.room.stable_candidates count={len(stable)} hwnds={[w['hwnd'] for w in stable]}")
    return stable


class RoomManagerMixin:
    """KK 房间操作 mixin。依赖 self.dm（DmClient）和 self.kk_cfg（dict）。"""

    def start_game(self, dm: DmClient, room_hwnd: int = 0, stop_event=None) -> bool:
        """在KK房间中点击开始游戏按钮。

        先关闭挡在前面的 KK 弹窗（弹窗会导致开始按钮无法点击），
        找到房间窗口后 OCR 验证按钮文本为"开始游戏"再点击。

        :param room_hwnd: 已知的房间句柄，传入时跳过 dismiss_room_popups 检测
        :param stop_event: 停止事件，点击开始后的等待期间设置时抛 StopTaskError
        :return: True=成功点击开始游戏, False=按钮文本不是"开始游戏"
        """
        room_cfg = self.kk_cfg.get("room", {})
        room_size = tuple(room_cfg.get("window_size", [1324, 904]))

        if not room_hwnd:
            room_hwnd = self.dismiss_room_popups(dm, room_size)
        if not room_hwnd:
            logger.error("未找到 KK 房间窗口")
            dm.save_screenshot(label="kk_room_not_found", force=True)
            return False

        try:
            dm.set_client_size(room_hwnd, *room_size)
            logger.info(f"房间窗口已统一尺寸: {room_size}")
        except Exception as e:
            logger.warning(f"设置房间尺寸失败: {e}")

        start_game_keyword = room_cfg.get("start_game_keyword", "开始游戏")
        ocr_area = room_cfg.get("start_button_ocr_area_coords", [0, 0, 0, 0])
        start_coords = room_cfg.get("start_button_coords", [0, 0])

        bind_cfg = resolve_bind_cfg(self.kk_cfg)
        with dm.bind_window(room_hwnd, bind_cfg=bind_cfg):
            # OCR 验证按钮文本是否为"开始游戏"
            if ocr_area != [0, 0, 0, 0]:
                lines = self.ocr_kk_lines(
                    room_hwnd,
                    {"area_coords": ocr_area},
                )
                button_text = ""
                for line in lines:
                    text = line.get("text", "").strip()
                    if text:
                        button_text = text
                        break
                if start_game_keyword in button_text:
                    logger.debug(f"OCR 确认开始按钮文本: {button_text}")
                else:
                    logger.debug(f"开始按钮视觉帧尚未更新（当前: {button_text}），按业务状态继续点击")

            dm.move_to(*start_coords)
            time.sleep(0.2)
            dm.left_click()
        logger.debug("已点击开始游戏，等待进入war3")
        if stop_event is not None:
            if stop_event.wait(room_cfg["start_wait_time"]):
                raise StopTaskError("用户请求停止任务")
        else:
            time.sleep(room_cfg["start_wait_time"])
        return True

    def dismiss_room_popups(self, dm: DmClient, room_size: tuple = None, owner_pid: int = 0) -> int:
        """清理目标 KK 进程的房间弹窗，并通过按钮状态 OCR 返回房间句柄。"""
        owner_pid = owner_pid or self_kk_pid(self, self.kk_cfg)
        popup_cfg = self.kk_cfg.get("popup", {})
        offset_x, offset_y = popup_cfg.get("close_offset", [15, 15])
        protected_keywords = popup_cfg.get("protected_keywords", [])
        popup_class = self.kk_cfg.get("create_room_window_class", "")
        min_width, min_height = self.kk_cfg.get("min_business_window_size", [200, 200])
        attempted_hwnds = set()

        for _ in range(5):
            room_hwnd = self._find_room_window(dm, owner_pid=owner_pid)
            if room_hwnd:
                return room_hwnd
            if not popup_class:
                break

            popup_hwnd = 0
            window_title = self.kk_cfg.get("window_title", "")
            for w in dm.find_windows(popup_class, window_title, owner_pid):
                hwnd = w["hwnd"]
                if hwnd in attempted_hwnds:
                    continue
                try:
                    x1, y1, x2, y2 = dm.get_client_rect(hwnd)
                    if x2 - x1 < min_width or y2 - y1 < min_height:
                        continue
                except Exception:
                    continue
                popup_hwnd = hwnd
                break
            if not popup_hwnd:
                break

            try:
                x1, y1, x2, y2 = dm.get_client_rect(popup_hwnd)
                lines = self.ocr_kk_lines(
                    popup_hwnd,
                    {"area_coords": [0, 0, x2 - x1, y2 - y1]},
                )
            except Exception as e:
                logger.warning(f"识别 KK 弹窗 {popup_hwnd} 失败: {e}")
                break

            all_text = " ".join(line.get("text", "") for line in lines)
            if any(keyword in all_text for keyword in protected_keywords):
                logger.debug(f"窗口 {popup_hwnd} 含保护关键词，跳过关闭: {all_text}")
                break

            attempted_hwnds.add(popup_hwnd)
            logger.warning(f"检测到 KK 弹窗: hwnd={popup_hwnd}，尝试点击右上角 X 关闭")
            if not dm.close_window_by_x(popup_hwnd, offset_x, offset_y, bind_cfg=resolve_bind_cfg(self.kk_cfg)):
                break
            time.sleep(0.3)

        return self._find_room_window(dm, owner_pid=owner_pid)

    def _candidate_reject_reason(self, hwnd: int, owner_pid: int = 0) -> str:
        return candidate_reject_reason(self.kk_cfg, hwnd, owner_pid)

    def _stable_window_candidates(self, dm: DmClient, candidates: list, owner_pid: int) -> list:
        return stable_window_candidates(
            self.kk_cfg,
            dm,
            candidates,
            owner_pid,
            reject_reason_fn=lambda hwnd: self._candidate_reject_reason(hwnd, owner_pid),
        )

    def _iter_room_windows(self, dm: DmClient, owner_pid: int = 0):
        """按需迭代房间窗口；调用方取第一个时不会继续扫描后续候选。"""
        owner_pid = owner_pid or self_kk_pid(self, self.kk_cfg)
        window_class = self.kk_cfg.get("window_class", "")
        id_area = self.kk_cfg.get("room", {}).get("room_id_ocr_area_coords", [0, 0, 0, 0])
        if not window_class or id_area == [0, 0, 0, 0]:
            return

        window_title = self.kk_cfg.get("window_title", "")
        candidates = dm.find_windows(window_class, window_title, owner_pid)
        summary = "; ".join(f"hwnd={w['hwnd']} rect={w.get('rect')}" for w in candidates)
        trace(f"kk.room.candidates owner_pid={owner_pid} count={len(candidates)} {summary}")
        for w in self._stable_window_candidates(dm, candidates, owner_pid):
            if self._check_room_window(dm, w["hwnd"]):
                yield w["hwnd"]

    def find_room_windows(self, dm: DmClient, owner_pid: int = 0) -> list:
        """按 PID、类名枚举候选窗口，OCR 左上角"房间号：xxx"区域确认房间窗口。

        KK 大厅和房间类名/标题相同，尺寸过滤不严谨（窗口可能被拉伸），
        以房间特有的"房间号"文本为准；尺寸仅用于把基准 OCR 区域按比例换算。
        """
        return list(self._iter_room_windows(dm, owner_pid=owner_pid))

    def _check_room_window(self, dm: DmClient, hwnd: int) -> bool:
        """OCR 候选窗口左上角"房间号：xxx"区域判断是否为房间窗口。

        结果按 hwnd 缓存（_room_verdicts）：同一 hwnd 只会是房间或不是房间，
        验过一次的窗口在后续枚举/认领重扫中不再重复取帧。
        """
        room_cfg = self.kk_cfg.get("room", {})
        room_size = tuple(room_cfg.get("window_size", [1224, 904]))
        id_area = room_cfg.get("room_id_ocr_area_coords", [0, 0, 0, 0])
        id_keyword = room_cfg.get("room_id_keyword", "房间号")
        min_width, min_height = self.kk_cfg.get("min_business_window_size", [200, 200])
        if id_area == [0, 0, 0, 0]:
            return False
        verdicts = getattr(self, "_room_verdicts", None)
        if verdicts is None:
            verdicts = self._room_verdicts = {}
        if hwnd in verdicts:
            return verdicts[hwnd]
        try:
            x1, y1, x2, y2 = dm.get_client_rect(hwnd)
            width, height = x2 - x1, y2 - y1
            if width < min_width or height < min_height:
                return False
            # 候选窗口尺寸未必等于基准尺寸，按比例缩放 OCR 区域
            scale_x = width / room_size[0]
            scale_y = height / room_size[1]
            scaled_area = [
                round(id_area[0] * scale_x),
                round(id_area[1] * scale_y),
                round(id_area[2] * scale_x),
                round(id_area[3] * scale_y),
            ]
            trace(
                f"kk.room.check.before_ocr hwnd={hwnd} client=({width},{height}) "
                f"rect=({x1},{y1},{x2},{y2}) area={scaled_area}"
            )
            lines = self.ocr_kk_lines(hwnd, {"area_coords": scaled_area})
            text = " ".join(line.get("text", "") for line in lines)
            trace(f"kk.room.check.after_ocr hwnd={hwnd} lines={len(lines)} text={text[:80]!r}")
            verdicts[hwnd] = id_keyword in text
            if verdicts[hwnd]:
                logger.debug(f"识别到 KK 房间窗口: hwnd={hwnd}, size=({width}x{height})")
            return verdicts[hwnd]
        except Exception as e:
            trace(f"kk.room.check.exception hwnd={hwnd} error={e}")
            logger.debug(f"识别 KK 房间候选窗口 {hwnd} 失败: {e}")
            return False

    def _find_room_window(self, dm: DmClient, owner_pid: int = 0) -> int:
        """枚举房间窗口并返回第一个；命中后立即停止，不扫描后续瞬态候选。"""
        return next(self._iter_room_windows(dm, owner_pid=owner_pid), 0)

    def handle_disconnect_dialog(self, dm: DmClient, owner_pid: int = 0) -> bool:
        """检测并处理 KK 掉线重连弹窗。

        弹窗类名与 create_room_window_class 相同，通过窗口尺寸区分。
        多开时通过 owner_pid 只枚举本进程的窗口，避免误操作其他账号的弹窗。

        :param owner_pid: 所属 KK 进程 PID，>0 时按 PID 枚举；为 0 时读注册表缓存的本账号 kk_pid
        :return: True=检测到弹窗并已处理, False=未检测到弹窗
        """
        owner_pid = owner_pid or self_kk_pid(self, self.kk_cfg)
        dialog_cfg = self.kk_cfg.get("disconnect_dialog", {})
        popup_class = self.kk_cfg.get("create_room_window_class", "")
        expect_size = dialog_cfg.get("window_size", [440, 260])

        # 按 PID + 类名 + 标题枚举，找到尺寸匹配的掉线弹窗
        target_hwnd = 0
        window_title = self.kk_cfg.get("window_title", "")
        for w in dm.find_windows(popup_class, window_title, owner_pid):
            hwnd = w["hwnd"]
            try:
                x1, y1, x2, y2 = dm.get_client_rect(hwnd)
                if (x2 - x1, y2 - y1) == tuple(expect_size):
                    target_hwnd = hwnd
                    break
            except Exception:
                continue
        if not target_hwnd:
            return False
        logger.warning("检测到 KK 掉线重连弹窗，点击取消重连")
        try:
            dm.set_client_size(target_hwnd, *expect_size)
        except Exception as e:
            logger.warning(f"设置掉线弹窗尺寸失败: {e}")
        coords = dialog_cfg.get("cancel_button_coords", [317, 192])
        # 必须在 bind 上下文内点击：未绑定时 MoveTo 按屏幕坐标解释，客户区坐标会落空
        with dm.bind_window(target_hwnd, bind_cfg=resolve_bind_cfg(self.kk_cfg)):
            dm.move_to(*coords)
            time.sleep(0.2)
            dm.left_click()
        logger.info("已点击取消重连按钮，等待回到房间")
        time.sleep(dialog_cfg.get("cancel_wait_time", 3))
        return True
