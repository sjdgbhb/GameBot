"""任务运行控制 — Tkinter 暗黑风格弹窗 + 快捷键停止。

在子线程中运行任务，主线程显示 Tkinter 弹窗并监听小键盘减号（NumPad-）停止信号。
启动前有倒计时，按小键盘减号可随时停止任务。
任务通过 progress_callback 回调报告进度信息。

使用方式：
  from GameBot.runner.ui import run_with_float_window

  def task_func(stop_event, progress_callback):
      progress_callback("成功 3 / 40")
      while not stop_event.is_set():
          ...

  run_with_float_window("钓鱼", task_func)
"""

import ctypes
import inspect
import threading
import time
import tkinter as tk
from typing import Callable, List, Optional

# 暗黑主题配色与部件（与 config_select 配置选择窗口共用）
from GameBot.runner.ui.theme import (
    BG,
    DANGER,
    FONT,
    GOLD,
    TEXT,
    make_frameless_window,
    make_title_bar,
    set_dpi_aware,
)
from GameBot.utils import StopTaskError, logger

_VK_NUMPAD_SUBTRACT = 0x6D  # 小键盘减号
_user32 = ctypes.windll.user32


def _call_task_func(task_func, stop_event, progress_callback, progress_lines_callback, warmup_state=None):
    """按任务函数签名调用任务；仅在其声明支持时传入 warmup_result。"""
    sig = inspect.signature(task_func)
    accepts_kwargs = any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values())
    kwargs = {}
    if "progress_lines_callback" in sig.parameters or accepts_kwargs:
        kwargs["progress_lines_callback"] = progress_lines_callback
    if warmup_state is not None and ("warmup_result" in sig.parameters or accepts_kwargs):
        kwargs["warmup_result"] = warmup_state.get("result")
    task_func(stop_event, progress_callback, **kwargs)


def _run_task_after_countdown(
    task_func,
    stop_event,
    progress_callback,
    progress_lines_callback,
    countdown_done_event,
    warmup_done_event=None,
    warmup_state=None,
    task_started=None,
):
    """倒计时 + warmup 完成屏障后的任务调用编排（模块级便于离线测试）。

    warmup_func 的契约是只做窗口无关初始化；本函数在 countdown_done_event
    置位前绝不调用任务函数，因此窗口认领、绑定、截图/OCR 与输入注入不会被提前。
    """
    while not countdown_done_event.is_set() and not stop_event.is_set():
        time.sleep(0.05)
    if stop_event.is_set():
        return False

    if warmup_done_event is not None:
        while not warmup_done_event.is_set() and not stop_event.is_set():
            time.sleep(0.05)
        if stop_event.is_set():
            return False
        error = (warmup_state or {}).get("error")
        if error is not None:
            raise RuntimeError(f"启动预热失败: {error}") from error

    if task_started is not None:
        task_started["value"] = True
    _call_task_func(task_func, stop_event, progress_callback, progress_lines_callback, warmup_state)
    return True


def _call_warmup_func(warmup_func, stop_event, progress_callback):
    """按 warmup 函数声明传入编排上下文；默认零参数 warmup 保持简单。"""
    sig = inspect.signature(warmup_func)
    accepts_kwargs = any(p.kind == p.VAR_KEYWORD for p in sig.parameters.values())
    kwargs = {}
    if "stop_event" in sig.parameters or accepts_kwargs:
        kwargs["stop_event"] = stop_event
    if "progress_callback" in sig.parameters or accepts_kwargs:
        kwargs["progress_callback"] = progress_callback
    return warmup_func(**kwargs)


def _cleanup_unused_warmup(warmup_thread, warmup_state, task_started, warmup_cleanup) -> bool:
    """清理未被任务消费的 warmup 结果；返回是否执行了 cleanup。"""
    if warmup_thread is None or task_started.get("value") or warmup_cleanup is None:
        return False
    if warmup_thread.is_alive():
        warmup_thread.join(timeout=10)
    if warmup_thread.is_alive():
        logger.warning("启动预热线程未在超时内结束，跳过 warmup_cleanup 以避免并发清理")
        return False
    try:
        warmup_cleanup((warmup_state or {}).get("result"))
    except Exception as exc:
        logger.warning(f"启动预热资源清理失败: {exc}")
    return True


def run_with_float_window(
    title: str,
    task_func: Callable,
    countdown_seconds: int = 5,
    initial_progress: str = "",
    win_x: Optional[int] = None,
    win_y: Optional[int] = None,
    float_cfg: Optional[dict] = None,
    warmup_func: Optional[Callable] = None,
    warmup_cleanup: Optional[Callable] = None,
    startup_trace=None,
):
    """启动倒计时后在线程中运行任务，显示 Tkinter 弹窗并监听小键盘减号停止。

    :param title: 任务名称（用于弹窗标题和日志）
    :param task_func: 任务函数，接收 (stop_event, progress_callback) 参数；
                      若函数签名包含 progress_lines_callback，则额外传入多行进度回调
    :param countdown_seconds: 启动前倒计时秒数
    :param win_x: 浮窗 x 坐标（优先级高于 float_cfg）
    :param win_y: 浮窗 y 坐标（优先级高于 float_cfg）
    :param float_cfg: 浮窗配置字典（如 base.yaml 中的 float_window），从中读取 x/y
    :param warmup_func: 可选的窗口无关预热函数，浮窗启动时立即在独立线程执行；
                        可声明 stop_event/progress_callback 关键字参数；
                        禁止在其中执行窗口认领/绑定/截图/OCR/输入注入
    :param warmup_cleanup: 可选清理函数，接收 warmup_result；仅当 warmup 已启动但
                           任务因停止/失败未消费该结果时调用
    """
    win_w_cfg = None
    if float_cfg:
        if win_x is None:
            win_x = float_cfg.get("x")
        if win_y is None:
            win_y = float_cfg.get("y")
        win_w_cfg = float_cfg.get("width")
    stop_event = threading.Event()
    progress_text = {"value": initial_progress}
    progress_lines = {"value": []}
    progress_lock = threading.Lock()

    def progress_callback(text: str):
        with progress_lock:
            progress_text["value"] = text

    def progress_lines_callback(lines: List[str]):
        with progress_lock:
            progress_lines["value"] = lines

    # NumPad- 全局热键轮询
    def _poll_stop_key():
        prev = False
        while not stop_event.is_set():
            cur = bool(_user32.GetAsyncKeyState(_VK_NUMPAD_SUBTRACT) & 0x8000)
            if cur and not prev:
                stop_event.set()
                break
            prev = cur
            time.sleep(0.05)

    stop_key_thread = threading.Thread(target=_poll_stop_key, daemon=True, name="StopKeyListener")
    stop_key_thread.start()

    # 倒计时阶段；countdown_done_event 是任务线程进入窗口相关路径前的硬屏障
    countdown_active = True
    countdown_done_event = threading.Event()
    warmup_done_event = threading.Event() if warmup_func is not None else None
    warmup_state = {"result": None, "error": None} if warmup_func is not None else None
    task_started = {"value": False}

    def _run_warmup():
        try:
            warmup_state["result"] = _call_warmup_func(warmup_func, stop_event, progress_callback)
        except Exception as exc:
            warmup_state["error"] = exc
        finally:
            warmup_done_event.set()

    warmup_thread = None
    if warmup_func is not None:
        warmup_thread = threading.Thread(target=_run_warmup, daemon=True, name="StartupWarmupThread")
        warmup_thread.start()

    def _run_task():
        try:
            _run_task_after_countdown(
                task_func,
                stop_event,
                progress_callback,
                progress_lines_callback,
                countdown_done_event,
                warmup_done_event=warmup_done_event,
                warmup_state=warmup_state,
                task_started=task_started,
            )
        except StopTaskError:
            pass  # 任务已被用户停止
        except Exception as e:
            progress_callback(f"任务异常: {e}")
            raise

    task_thread = threading.Thread(target=_run_task, daemon=True, name="TaskThread")
    task_thread.start()

    # ===== Tkinter 弹窗 =====
    # DPI 感知：非感知进程下 winfo_screenwidth 返回缩放后的逻辑像素，
    # 高缩放显示器上右侧定位会偏左（x 按缩小的逻辑宽度算）
    set_dpi_aware()
    root, inner = make_frameless_window()

    _minimized = {"flag": False}

    def _minimize():
        # overrideredirect 窗口没有任务栏按钮，直接 iconify 会彻底消失；
        # 先恢复原生边框让 Windows 生成任务栏入口，再最小化
        _minimized["flag"] = True
        root.overrideredirect(False)
        root.update_idletasks()
        root.iconify()

    def _on_deiconify(_e=None):
        # 从任务栏还原后重新套用无边框 + 置顶
        if not _minimized["flag"] or root.state() != "normal":
            return
        _minimized["flag"] = False
        root.overrideredirect(True)
        root.attributes("-topmost", True)

    def _show_stopping():
        hint_label.config(text="正在停止...", fg=DANGER)

    def _on_stop_click():
        # 关闭按钮：等效按 Num-（停止本脚本的运行）
        if not stop_event.is_set():
            stop_event.set()
            _show_stopping()

    # 标题栏：顶部金线 + 深色底金色标题；右侧提示兼作停止状态显示
    _title_label, hint_label, _drag = make_title_bar(
        root, inner, title, on_close=_on_stop_click, on_minimize=_minimize, hint="Num- 停止"
    )
    root.bind("<Map>", _on_deiconify)

    # 状态行：计时（金色粗体）+ 进度文本（白色）
    status = tk.Frame(inner, bg=BG)
    status.pack(fill=tk.X, padx=12, pady=(8, 10))
    time_label = tk.Label(status, text=f"{countdown_seconds}s", font=(FONT, 10, "bold"), bg=BG, fg=GOLD)
    time_label.pack(side=tk.LEFT)
    prog_label = tk.Label(status, text=initial_progress, font=(FONT, 10), bg=BG, fg=TEXT, anchor="w")
    prog_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(10, 0))

    # 多行进度区域（用于显示各装备拾取进度等）
    max_lines = 8  # 最多显示 7 件装备 + 1 行 "..."
    lines_frame = tk.Frame(inner, bg=BG)
    lines_frame.pack(fill=tk.X, padx=12)
    line_labels: List[tk.Label] = []

    # 窗口大小和位置：默认右侧，垂直 1/4 处；高度按内容自适应（有多行进度时自动增高）
    win_w = win_w_cfg if win_w_cfg else 300
    root.update_idletasks()
    win_h = root.winfo_reqheight()
    screen_w = root.winfo_screenwidth()
    screen_h = root.winfo_screenheight()
    x = win_x if win_x is not None else screen_w - win_w - 20
    y = win_y if win_y is not None else (screen_h - win_h) // 6 + 250
    root.geometry(f"{win_w}x{win_h}+{x}+{y}")

    def _refresh_lines():
        nonlocal win_h
        with progress_lock:
            lines_data = list(progress_lines["value"])
        # 超出最大行数时截断，末行显示 "..."
        if len(lines_data) > max_lines:
            lines_data = lines_data[: max_lines - 1] + ["..."]
        # 调整 Label 数量
        while len(line_labels) < len(lines_data):
            lbl = tk.Label(lines_frame, text="", font=(FONT, 10), bg=BG, fg=TEXT, anchor="w")
            lbl.pack(fill=tk.X, pady=(0, 2))
            line_labels.append(lbl)
        while len(line_labels) > len(lines_data):
            line_labels.pop().destroy()
        for lbl, text in zip(line_labels, lines_data):
            lbl.config(text=text)
        # 末行留底边距：有多行进度时补 8px，与状态行下边距一致
        lines_frame.pack_configure(pady=(0, 8 if lines_data else 0))
        # 动态调整窗口高度；拖动过则保持当前位置，否则按默认布局定位
        root.update_idletasks()
        new_h = root.winfo_reqheight()
        if new_h != win_h:
            win_h = new_h
            if _drag["moved"]:
                root.geometry(f"{win_w}x{win_h}+{root.winfo_x()}+{root.winfo_y()}")
            else:
                new_y = win_y if win_y is not None else (screen_h - win_h) // 6 + 250
                root.geometry(f"{win_w}x{win_h}+{x}+{new_y}")

    def _set_status(time_text: str):
        with progress_lock:
            prog = progress_text["value"]
        time_label.config(text=time_text)
        prog_label.config(text=prog)

    start_time = [None]
    countdown_started = [False]

    def _update():
        # 兜底：<Map> 事件未触发时也能完成还原后的无边框重置
        _on_deiconify()
        if stop_event.is_set():
            _show_stopping()
            root.update_idletasks()
            if task_thread.is_alive():
                task_thread.join(timeout=10)
            root.after(500, root.destroy)
            return

        if countdown_active:
            # 倒计时由 _do_countdown 单独驱动，这里只检查是否需要启动倒计时
            if not countdown_started[0]:
                countdown_started[0] = True
                _do_countdown(countdown_seconds)
        else:
            # 更新运行时间
            if start_time[0] is not None:
                elapsed = time.time() - start_time[0]
                h = int(elapsed // 3600)
                m = int((elapsed % 3600) // 60)
                s = int(elapsed % 60)
                _set_status(f"{h:02d}:{m:02d}:{s:02d}")
                _refresh_lines()

            if not task_thread.is_alive():
                root.after(1000, root.destroy)
                return

        root.after(200, _update)

    def _do_countdown(remaining):
        if stop_event.is_set() or not countdown_active:
            return
        if remaining <= 0:
            _start_running()
            return
        _set_status(f"{remaining}s")
        root.after(1000, lambda: _do_countdown(remaining - 1))

    def _start_running():
        nonlocal countdown_active
        countdown_active = False
        countdown_done_event.set()
        if startup_trace is not None:
            startup_trace.mark("countdown_done")
        start_time[0] = time.time()

    # 窗口布局完成后立即进入 5s 倒计时；首帧倒计时仍是完整 1s，
    # 只是不再额外空等首个 _update 的 100ms 调度延迟。
    countdown_started[0] = True
    root.after_idle(lambda: _do_countdown(countdown_seconds))
    root.after(100, _update)
    root.mainloop()

    # 确保任务线程结束
    stop_event.set()
    if task_thread.is_alive():
        task_thread.join(timeout=10)

    # warmup 已创建但任务尚未消费（倒计时内停止或预热失败）时显式清理资源，
    # 避免 dm_bridge 等子进程成为孤儿；warmup 仍在运行时不并发清理，等待其结束。
    _cleanup_unused_warmup(warmup_thread, warmup_state, task_started, warmup_cleanup)
