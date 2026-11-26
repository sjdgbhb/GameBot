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
from GameBot.utils import StopTaskError

_VK_NUMPAD_SUBTRACT = 0x6D  # 小键盘减号
_user32 = ctypes.windll.user32


def run_with_float_window(
    title: str,
    task_func: Callable,
    countdown_seconds: int = 5,
    initial_progress: str = "",
    win_x: Optional[int] = None,
    win_y: Optional[int] = None,
    float_cfg: Optional[dict] = None,
):
    """启动倒计时后在线程中运行任务，显示 Tkinter 弹窗并监听小键盘减号停止。

    :param title: 任务名称（用于弹窗标题和日志）
    :param task_func: 任务函数，接收 (stop_event, progress_callback) 参数；
                      若函数签名包含 progress_lines_callback，则额外传入多行进度回调
    :param countdown_seconds: 启动前倒计时秒数
    :param win_x: 浮窗 x 坐标（优先级高于 float_cfg）
    :param win_y: 浮窗 y 坐标（优先级高于 float_cfg）
    :param float_cfg: 浮窗配置字典（如 base.toml 中的 [float_window]），从中读取 x/y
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

    # 倒计时阶段
    countdown_active = True

    def _run_task():
        # 等待倒计时结束
        while countdown_active and not stop_event.is_set():
            time.sleep(0.1)
        if stop_event.is_set():
            return
        try:
            sig = inspect.signature(task_func)
            if "progress_lines_callback" in sig.parameters or any(
                p.kind == p.VAR_KEYWORD for p in sig.parameters.values()
            ):
                task_func(stop_event, progress_callback, progress_lines_callback=progress_lines_callback)
            else:
                task_func(stop_event, progress_callback)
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
        start_time[0] = time.time()

    root.after(100, _update)
    root.mainloop()

    # 确保任务线程结束
    stop_event.set()
    if task_thread.is_alive():
        task_thread.join(timeout=10)
