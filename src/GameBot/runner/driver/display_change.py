"""显示模式变化监听 — 隐藏窗口接收 WM_DISPLAYCHANGE 广播。

背景：显示器断电/重连（DP 热插拔）、独占全屏程序切换分辨率等都会广播
WM_DISPLAYCHANGE。war3 在这些事件后可能把窗口几何（客户区尺寸）的
内部缓存留在过期值上，表现为游戏光标按旧比例尺换算、与系统光标错位
（实测为缩放型失配）；外部无法检测 war3 的内部缓存，只能以该事件为
"可能损坏"的信号，由任务在安全检查点做一次真实 resize（WM_SIZE）
让 war3 重算几何。

用法：业务侧调用 display_change_seq() 取当前事件序号，与上次值比对即可。
"""

import threading

_WM_DISPLAYCHANGE = 0x007E

_seq = 0  # 显示模式变化事件计数（单调递增，仅监听线程写）
_started = False  # 监听线程是否已尝试启动
_start_failed = False  # 启动失败标记（无 pywin32/环境异常时降级为不监听）
_start_lock = threading.Lock()


def display_change_seq() -> int:
    """当前显示模式变化事件序号。

    调用方保存上次返回值，比对不一致即期间发生过显示模式变化。
    监听不可用（非 Windows/无 pywin32/创建失败）时恒为 0。
    """
    _ensure_started()
    return _seq


def _wnd_proc(hwnd, msg, wparam, lparam):
    global _seq
    if msg == _WM_DISPLAYCHANGE:
        _seq += 1
    import win32gui

    return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)


def _thread_main():
    """创建隐藏顶层窗口跑消息循环，接收 WM_DISPLAYCHANGE 广播。

    不能用 HWND_MESSAGE 消息专用窗口——它不接收系统广播；
    必须是普通顶层窗口，不 ShowWindow 即保持隐藏。
    """
    try:
        import win32gui

        wc = win32gui.WNDCLASS()
        wc.lpfnWndProc = _wnd_proc
        wc.lpszClassName = "GameBotDisplayChangeSink"
        wc.hInstance = hinst = win32gui.GetModuleHandle(None)
        cls = win32gui.RegisterClass(wc)
        win32gui.CreateWindowEx(
            0,
            cls,
            "GameBotDisplayChangeSink",
            0,
            0,
            0,
            0,
            0,
            0,
            None,
            hinst,
            None,
        )
        win32gui.PumpMessages()
    except Exception as e:
        from GameBot.utils import logger

        logger.warning(f"显示模式变化监听不可用，自动修复降级关闭: {e}")


def _ensure_started():
    """首次调用时启动监听线程（daemon）；失败则永久降级为不监听。"""
    global _started, _start_failed
    if _started:
        return
    with _start_lock:
        if _started:
            return
        _started = True
        try:
            t = threading.Thread(target=_thread_main, name="display-change-sink", daemon=True)
            t.start()
        except Exception:
            _start_failed = True
