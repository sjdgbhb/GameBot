"""Tkinter 暗黑主题 — 浮窗与 EXE 配置选择窗口共用的配色与部件（极简深色风格）。

视觉规范：
- 窗口：无原生标题栏，1px 边框，深色底
- 标题栏：顶部 2px 金色细线 + 深色标题栏（金色粗体标题）+ 1px 分隔线
- 图标：Canvas 手绘（最小化横线 / 关闭交叉线），默认暗灰，悬停变金色
- 按钮：主按钮金色实底，次按钮细边框
"""

import ctypes
import tkinter as tk
from typing import Callable, Optional, Tuple

BG = "#0a0a12"  # 内容区底色
BG_ELEVATED = "#121220"  # 标题栏底色
ROW_SEL = "#22223a"  # 列表选中/悬停行底色
BORDER = "#3a3a56"  # 窗口边框与分隔线
GOLD = "#d4af37"
GOLD_BRIGHT = "#f0c040"
TEXT = "#f0f0f5"
TEXT_DIM = "#8c8cab"
DANGER = "#e74c3c"

FONT = "Microsoft YaHei UI"
TITLE_BAR_H = 30


def set_dpi_aware():
    """DPI 感知：高缩放显示器上避免逻辑像素导致的定位偏移与模糊。"""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def make_frameless_window() -> Tuple[tk.Tk, tk.Frame]:
    """无边框置顶窗口骨架：返回 (root, inner)，inner 为 1px 边框内的内容容器。"""
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=BORDER)
    inner = tk.Frame(root, bg=BG)
    inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
    return root, inner


def _icon_button(bar: tk.Frame, draw: Callable, on_click: Callable) -> tk.Canvas:
    btn = tk.Canvas(bar, width=26, height=TITLE_BAR_H, bg=BG_ELEVATED, highlightthickness=0, bd=0, cursor="hand2")

    def _paint(fg):
        btn.delete("icon")
        draw(btn, fg)

    _paint(TEXT_DIM)
    btn.bind("<Enter>", lambda _e: _paint(GOLD))
    btn.bind("<Leave>", lambda _e: _paint(TEXT_DIM))
    btn.bind("<Button-1>", lambda _e: on_click())
    return btn


def _draw_close(c: tk.Canvas, fg: str):
    c.create_line(9, 11, 17, 19, fill=fg, width=2, tags="icon")
    c.create_line(17, 11, 9, 19, fill=fg, width=2, tags="icon")


def _draw_min(c: tk.Canvas, fg: str):
    c.create_line(8, 15, 18, 15, fill=fg, width=2, tags="icon")


def make_title_bar(
    root: tk.Tk,
    parent: tk.Frame,
    title: str,
    on_close: Callable,
    on_minimize: Optional[Callable] = None,
    hint: str = "",
) -> Tuple[tk.Label, tk.Label, dict]:
    """标题栏（可拖动）：返回 (标题 Label, 右侧提示 Label, 拖动状态 {"moved": bool})。

    :param hint: 右侧小字提示（如 "Num- 停止"），可后续改文字/颜色复用为状态提示
    """
    tk.Frame(parent, bg=GOLD, height=2).pack(fill=tk.X)
    bar = tk.Frame(parent, bg=BG_ELEVATED, height=TITLE_BAR_H)
    bar.pack(fill=tk.X)
    bar.pack_propagate(False)
    title_label = tk.Label(bar, text=title, bg=BG_ELEVATED, fg=GOLD, font=(FONT, 10, "bold"))
    title_label.pack(side=tk.LEFT, padx=12)

    _icon_button(bar, _draw_close, on_close).pack(side=tk.RIGHT, padx=(0, 4))
    if on_minimize is not None:
        _icon_button(bar, _draw_min, on_minimize).pack(side=tk.RIGHT)
    hint_label = tk.Label(bar, text=hint, bg=BG_ELEVATED, fg=TEXT_DIM, font=(FONT, 8))
    hint_label.pack(side=tk.RIGHT, padx=(0, 4))
    tk.Frame(parent, bg=BORDER, height=1).pack(fill=tk.X)

    # overrideredirect 无原生标题栏，拖动自己实现
    drag = {"dx": 0, "dy": 0, "moved": False}

    def _start(e):
        drag["dx"] = e.x_root - root.winfo_x()
        drag["dy"] = e.y_root - root.winfo_y()

    def _motion(e):
        drag["moved"] = True
        root.geometry(f"+{e.x_root - drag['dx']}+{e.y_root - drag['dy']}")

    for w in (bar, title_label, hint_label):
        w.bind("<ButtonPress-1>", _start)
        w.bind("<B1-Motion>", _motion)
        w.config(cursor="fleur")
    return title_label, hint_label, drag


def make_primary_button(parent: tk.Frame, text: str, command: Callable) -> tk.Label:
    """主按钮：金色实底。"""
    btn = tk.Label(parent, text=text, bg=GOLD, fg=BG, font=(FONT, 10, "bold"), padx=24, pady=6, cursor="hand2")
    btn.bind("<Button-1>", lambda _e: command())
    btn.bind("<Enter>", lambda _e: btn.config(bg=GOLD_BRIGHT))
    btn.bind("<Leave>", lambda _e: btn.config(bg=GOLD))
    return btn


def make_secondary_button(parent: tk.Frame, text: str, command: Callable) -> tk.Frame:
    """次按钮：1px 细边框（外层 Frame 作边框）。"""
    wrap = tk.Frame(parent, bg=BORDER)
    btn = tk.Label(wrap, text=text, bg=BG, fg=TEXT_DIM, font=(FONT, 10), padx=22, pady=5, cursor="hand2")
    btn.pack(padx=1, pady=1)
    btn.bind("<Button-1>", lambda _e: command())
    btn.bind("<Enter>", lambda _e: (btn.config(fg=TEXT), wrap.config(bg=TEXT_DIM)))
    btn.bind("<Leave>", lambda _e: (btn.config(fg=TEXT_DIM), wrap.config(bg=BORDER)))
    return wrap
