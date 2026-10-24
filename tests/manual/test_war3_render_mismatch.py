"""war3 渲染失配诊断（只读，不注入输入、不改窗口）。

用途：显示器断电/显示模式变化后，war3 窗口出现"画面锚定左上 + 右/下白边 +
双光标错位"时运行，验证"back buffer 尺寸滞后于客户区"假设：
    客户区尺寸（GetClientRect）== 标定 1902x1033，而帧内实际有渲染内容的
    宽度更小 → 失配宽度 = 客户区宽 - 内容宽 ≈ 白边宽度。

运行：uv run python tests/manual/test_war3_render_mismatch.py
"""

import ctypes
from ctypes import wintypes

import numpy as np

_user32 = ctypes.windll.user32
_dwmapi = ctypes.windll.dwmapi

DWMWA_EXTENDED_FRAME_BOUNDS = 9


def _enum_war3_windows():
    """枚举所有 war3 窗口（按类名），返回 hwnd 列表。"""
    results = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @WNDENUMPROC
    def _cb(hwnd, _lparam):
        buf = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(hwnd, buf, 64)
        if buf.value == "Warcraft III":
            results.append(hwnd)
        return True

    _user32.EnumWindows(_cb, 0)
    return results


def _window_rect(hwnd):
    rc = wintypes.RECT()
    _user32.GetWindowRect(hwnd, ctypes.byref(rc))
    return rc.left, rc.top, rc.right, rc.bottom


def _client_info(hwnd):
    rc = wintypes.RECT()
    _user32.GetClientRect(hwnd, ctypes.byref(rc))
    pt = wintypes.POINT(0, 0)
    _user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return (rc.right, rc.bottom), (pt.x, pt.y)


def _dwm_rect(hwnd):
    rc = wintypes.RECT()
    hr = _dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rc), ctypes.sizeof(rc)
    )
    return None if hr != 0 else (rc.left, rc.top, rc.right, rc.bottom)


def _flat_run_size(scores, thresh=5.0):
    """从末尾向前数"平坦"（std 低于阈值）的连续段长度。"""
    n = 0
    for s in scores[::-1]:
        if s < thresh:
            n += 1
        else:
            break
    return n


def diagnose(hwnd):
    (cw, ch), (cx, cy) = _client_info(hwnd)
    wr = _window_rect(hwnd)
    dr = _dwm_rect(hwnd)
    print(f"\n=== hwnd={hwnd} ===")
    print(f"窗口矩形 GetWindowRect : {wr}（{wr[2]-wr[0]}x{wr[3]-wr[1]}）")
    print(f"DWM 可见矩形           : {dr}")
    print(f"客户区原点(屏幕)       : ({cx}, {cy})")
    print(f"客户区尺寸 GetClientRect: {cw}x{ch}（标定 1902x1033）")
    print(f"最小化                 : {bool(_user32.IsIconic(hwnd))}")

    from GameBot.runner.driver.wgc_capture import WgcCapture

    cap = WgcCapture.for_hwnd(hwnd)
    frame = cap.grab_window()  # BGRA 整窗帧
    fh, fw = frame.shape[:2]
    print(f"WGC 帧尺寸             : {fw}x{fh}")

    # 客户区在帧内的偏移/尺寸（内部函数，诊断用）
    (ox, oy), (fcw, fch) = cap._client_offset(frame)
    print(f"帧内客户区偏移         : ({ox}, {oy})，帧内客户区尺寸 {fcw}x{fch}")
    client = frame[oy : oy + fch, ox : ox + fcw, :3].astype(np.float32)

    # 每列/每行的纵向/横向像素离散度：死区（未绘制）是平坦纯色
    col_score = client.std(axis=0).mean(axis=1)  # 长度 fcw
    row_score = client.std(axis=1).mean(axis=1)  # 长度 fch
    right_band = _flat_run_size(col_score)
    bottom_band = _flat_run_size(row_score)
    print(f"右缘死区宽度           : {right_band}px")
    print(f"下缘死区高度           : {bottom_band}px")
    if right_band:
        mean_color = client[:, fcw - 5 :, :].mean(axis=(0, 1))
        print(f"死区均值颜色 (B,G,R)   : {mean_color.round(1)}")
    if right_band or bottom_band:
        print(f"推断渲染目标尺寸       : {fcw-right_band}x{fch-bottom_band}")
        print("→ 客户区未变而渲染画面缩水：back buffer 失配确认")
    else:
        print("→ 帧内无死区，渲染与客户区一致（或失配表现为其他形态）")

    # 整窗帧与客户区裁剪各存一份供目测
    import os
    import tempfile

    out_dir = os.path.join(tempfile.gettempdir(), "gamebot_diag")
    os.makedirs(out_dir, exist_ok=True)
    p_win = os.path.join(out_dir, f"war3_{hwnd}_window.png")
    p_client = os.path.join(out_dir, f"war3_{hwnd}_client.png")
    cap.save(p_win)
    cap.save(p_client, (0, 0, fcw, fch))
    print(f"帧已保存               : {p_win}")
    print(f"客户区裁剪             : {p_client}")


def main():
    print(f"桌面分辨率: {_user32.GetSystemMetrics(0)}x{_user32.GetSystemMetrics(1)}")
    hwnds = _enum_war3_windows()
    print(f"war3 窗口: {hwnds}")
    if not hwnds:
        print("未找到 war3 窗口")
        return
    for hwnd in hwnds:
        try:
            diagnose(hwnd)
        except Exception as e:
            print(f"hwnd={hwnd} 诊断失败: {e}")


if __name__ == "__main__":
    main()
