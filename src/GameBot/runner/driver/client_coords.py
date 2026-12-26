"""客户区逻辑坐标归一化。

业务坐标统一按配置基准客户区（默认 1902x1033）标定。窗口实在无法
resize 到基准尺寸时，窗口管理层把 hwnd 注册到这里；输入注入和 WGC 取帧
在边界处完成逻辑坐标 ↔ 物理客户区坐标换算，业务层不感知尺寸差异。

注册信息只在当前进程内有效；窗口释放/重新对齐成功时必须注销，避免 hwnd
复用后沿用旧缩放关系。
"""

import ctypes
import threading
from ctypes import wintypes
from typing import Dict, Optional, Tuple

from GameBot.utils.logger import logger

_user32 = ctypes.windll.user32
_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetClientRect.restype = wintypes.BOOL

_lock = threading.Lock()
# hwnd -> {"logical": (w, h), "registered_physical": (w, h)}
_transforms: Dict[int, Dict[str, Tuple[int, int]]] = {}


def current_client_size(hwnd: int) -> Optional[Tuple[int, int]]:
    """用 Win32 读取当前客户区尺寸；窗口不存在/读取失败返回 None。"""
    if not hwnd:
        return None
    rc = wintypes.RECT()
    if not _user32.GetClientRect(int(hwnd), ctypes.byref(rc)):
        return None
    return int(rc.right), int(rc.bottom)


def register_client_coords(hwnd: int, logical_size, physical_size) -> bool:
    """为 hwnd 启用逻辑客户区坐标归一化。

    :param logical_size: 业务坐标基准尺寸 (w, h)
    :param physical_size: 注册时测得的实际客户区尺寸 (w, h)，仅作诊断/兜底
    :return: 实际启用缩放返回 True；尺寸一致时注销并返回 False
    """
    hwnd = int(hwnd)
    logical = (int(logical_size[0]), int(logical_size[1]))
    physical = (int(physical_size[0]), int(physical_size[1]))
    if logical == physical:
        unregister_client_coords(hwnd)
        return False
    if min(*logical, *physical) <= 0:
        logger.warning(f"客户区归一化参数非法，未启用: hwnd={hwnd}, logical={logical}, physical={physical}")
        return False
    with _lock:
        _transforms[hwnd] = {"logical": logical, "registered_physical": physical}
    sx = physical[0] / logical[0]
    sy = physical[1] / logical[1]
    logger.warning(
        f"客户区坐标归一化已启用: hwnd={hwnd}, 逻辑={logical[0]}x{logical[1]}, "
        f"物理={physical[0]}x{physical[1]}, scale=({sx:.4f},{sy:.4f})"
    )
    return True


def unregister_client_coords(hwnd: int) -> None:
    """注销 hwnd 的坐标归一化（幂等）。"""
    with _lock:
        _transforms.pop(int(hwnd), None)


def logical_client_size(hwnd: int) -> Optional[Tuple[int, int]]:
    """返回 hwnd 注册的逻辑客户区尺寸；未注册返回 None。"""
    with _lock:
        item = _transforms.get(int(hwnd or 0))
    return item["logical"] if item else None


def effective_scale(hwnd: int) -> Optional[Tuple[float, float]]:
    """返回逻辑→物理缩放系数；未注册或无法测量时返回 None。

    物理尺寸优先实时读取 Win32 客户区，避免窗口后续变化后仍按注册时的旧
    尺寸换算；读取失败才退化为注册时的尺寸。
    """
    with _lock:
        item = _transforms.get(int(hwnd or 0))
    if not item:
        return None
    logical = item["logical"]
    physical = current_client_size(hwnd) or item["registered_physical"]
    if min(*physical) <= 0:
        return None
    return physical[0] / logical[0], physical[1] / logical[1]


def scale_point_to_physical(hwnd: int, x, y) -> Tuple[int, int]:
    """把逻辑客户区坐标换算为当前物理客户区坐标；未注册时原样返回。"""
    scale = effective_scale(hwnd)
    if scale is None:
        return int(x), int(y)
    sx, sy = scale
    return round(float(x) * sx), round(float(y) * sy)


def scale_area_to_physical(hwnd: int, area) -> Tuple[int, int, int]:
    """把逻辑客户区矩形换算为当前物理客户区矩形；未注册时原样返回。"""
    x1, y1, x2, y2 = area
    scale = effective_scale(hwnd)
    if scale is None:
        return int(x1), int(y1), int(x2), int(y2)
    sx, sy = scale
    return (
        round(float(x1) * sx),
        round(float(y1) * sy),
        round(float(x2) * sx),
        round(float(y2) * sy),
    )


def clear_client_coords_for_test() -> None:
    """清空全部注册信息（仅测试使用）。"""
    with _lock:
        _transforms.clear()
