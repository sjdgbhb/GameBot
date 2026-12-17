"""窗口几何测量与闭环 resize（Win32）。

大漠 SetClientSize 依赖插件自己估算非客户区尺寸；跨 Windows 版本/DPI/主题
时估算可能错误。本模块直接测量外框与客户区，用当前误差迭代修正外框：

    new_outer = current_outer + (target_client - actual_client)

因此不依赖边框/标题栏厚度的先验值。主进程已在 driver.base 声明 DPI 感知，
这里读取和设置的是同一坐标体系下的真实像素。
"""

import ctypes
import time
from ctypes import wintypes
from typing import Dict, List, Optional, Tuple

GWL_STYLE = -16
GWL_EXSTYLE = -20
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_NOOWNERZORDER = 0x0200

_user32 = ctypes.windll.user32
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetClientRect.restype = wintypes.BOOL
_user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
_user32.ClientToScreen.restype = wintypes.BOOL
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsWindow.restype = wintypes.BOOL
_user32.IsZoomed.argtypes = [wintypes.HWND]
_user32.IsZoomed.restype = wintypes.BOOL
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.IsIconic.restype = wintypes.BOOL
_user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetWindowLongW.restype = ctypes.c_long
_user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
_user32.SetWindowPos.restype = wintypes.BOOL


def _rect_size(rect) -> Tuple[int, int]:
    return int(rect.right - rect.left), int(rect.bottom - rect.top)


def get_window_geometry(hwnd: int) -> Dict:
    """读取窗口外框、客户区、样式和 DPI 等诊断信息。"""
    hwnd = int(hwnd)
    if not hwnd or not _user32.IsWindow(hwnd):
        raise OSError(f"窗口不存在: hwnd={hwnd}")

    window_rect = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(window_rect)):
        raise OSError(f"GetWindowRect 失败: hwnd={hwnd}")
    client_rect = wintypes.RECT()
    if not _user32.GetClientRect(hwnd, ctypes.byref(client_rect)):
        raise OSError(f"GetClientRect 失败: hwnd={hwnd}")
    client_origin = wintypes.POINT(0, 0)
    if not _user32.ClientToScreen(hwnd, ctypes.byref(client_origin)):
        raise OSError(f"ClientToScreen 失败: hwnd={hwnd}")

    dpi = None
    get_dpi_for_window = getattr(_user32, "GetDpiForWindow", None)
    if get_dpi_for_window is not None:
        try:
            get_dpi_for_window.argtypes = [wintypes.HWND]
            get_dpi_for_window.restype = wintypes.UINT
            dpi = int(get_dpi_for_window(hwnd))
        except Exception:
            dpi = None

    outer_w, outer_h = _rect_size(window_rect)
    return {
        "hwnd": hwnd,
        "window_rect": (int(window_rect.left), int(window_rect.top), int(window_rect.right), int(window_rect.bottom)),
        "outer_size": (outer_w, outer_h),
        "client_origin": (int(client_origin.x), int(client_origin.y)),
        "client_size": (int(client_rect.right), int(client_rect.bottom)),
        "zoomed": bool(_user32.IsZoomed(hwnd)),
        "iconic": bool(_user32.IsIconic(hwnd)),
        "style": int(_user32.GetWindowLongW(hwnd, GWL_STYLE)),
        "exstyle": int(_user32.GetWindowLongW(hwnd, GWL_EXSTYLE)),
        "dpi": dpi,
    }


def format_window_geometry(geo: Optional[Dict]) -> str:
    """窗口几何信息单行文本，供诊断日志使用。"""
    if not geo:
        return "<无几何信息>"
    style = geo.get("style", 0) & 0xFFFFFFFF
    exstyle = geo.get("exstyle", 0) & 0xFFFFFFFF
    return (
        f"hwnd={geo.get('hwnd')} outer={geo.get('outer_size')} client={geo.get('client_size')} "
        f"window_rect={geo.get('window_rect')} client_origin={geo.get('client_origin')} "
        f"zoomed={geo.get('zoomed')} iconic={geo.get('iconic')} dpi={geo.get('dpi')} "
        f"style=0x{style:08X} exstyle=0x{exstyle:08X}"
    )


def set_window_outer_size(hwnd: int, width: int, height: int) -> None:
    """设置窗口外框尺寸（保持位置/Z 序/激活状态不变）。"""
    flags = SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOOWNERZORDER
    if not _user32.SetWindowPos(int(hwnd), 0, 0, 0, int(width), int(height), flags):
        raise OSError(ctypes.GetLastError(), f"SetWindowPos 失败: hwnd={hwnd}, size={width}x{height}")


def resize_client_closed_loop(
    hwnd: int,
    target_w: int,
    target_h: int,
    max_attempts: int = 4,
    settle_delay: float = 0.08,
) -> Tuple[bool, Optional[Dict], List[Dict]]:
    """按实际客户区误差闭环调整窗口，返回 (是否成功, 最终几何, 尝试记录)。

    每次读取当前外框和客户区，把外框尺寸修正 ``target - actual`` 的差值；
    不猜测标题栏/边框厚度。最多 ``max_attempts`` 次，仍不能精确命中时返回
    False，由上层决定是否启用坐标归一化兜底。
    """
    attempts: List[Dict] = []
    final_geo: Optional[Dict] = None
    target_w, target_h = int(target_w), int(target_h)

    for attempt in range(1, max(1, int(max_attempts)) + 1):
        try:
            before = get_window_geometry(hwnd)
        except Exception as e:
            attempts.append({"attempt": attempt, "error": f"读取调整前窗口几何失败: {e}"})
            break
        final_geo = before
        client_w, client_h = before["client_size"]
        if (client_w, client_h) == (target_w, target_h):
            return True, before, attempts

        outer_w, outer_h = before["outer_size"]
        new_outer = (outer_w + target_w - client_w, outer_h + target_h - client_h)
        record = {
            "attempt": attempt,
            "before_client": (client_w, client_h),
            "before_outer": (outer_w, outer_h),
            "target_outer": new_outer,
        }
        try:
            set_window_outer_size(hwnd, new_outer[0], new_outer[1])
        except Exception as e:
            record["error"] = str(e)
            attempts.append(record)
            break
        if settle_delay > 0:
            time.sleep(float(settle_delay))
        try:
            after = get_window_geometry(hwnd)
        except Exception as e:
            record["error"] = f"读取调整后窗口几何失败: {e}"
            attempts.append(record)
            break
        record["after_outer"] = after["outer_size"]
        record["after_client"] = after["client_size"]
        attempts.append(record)
        final_geo = after
        if after["client_size"] == (target_w, target_h):
            return True, after, attempts

    return False, final_geo, attempts
