"""EXE 启动配置选择窗口 — 与浮窗同一套暗黑风格（runner/ui/theme.py）。

入口流程：
1. list_task_options   — 列出 exe 同目录的配置文件（基础 + 变体）
2. select_task_config  — 弹出选择窗口；确认时按 target_player/文件名拿
   实例互斥锁（同一配置只允许一个实例运行），返回 (显示名, 配置路径)

交互：单击选中、双击/回车启动、上下键切换、ESC/关闭/取消退出。
"""

import ctypes
import sys
import tkinter as tk
from pathlib import Path
from typing import List, Optional, Tuple

from GameBot.runner.ui.theme import (
    BG,
    DANGER,
    FONT,
    GOLD,
    ROW_SEL,
    TEXT,
    TEXT_DIM,
    make_frameless_window,
    make_primary_button,
    make_secondary_button,
    make_title_bar,
    set_dpi_aware,
)

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

_INSTANCE_MUTEXES: List[int] = []  # 持有句柄防 GC；进程退出时内核自动释放
_WIN_W = 400
_ROW_H = 36
_MAX_VISIBLE_ROWS = 8


def _acquire_instance_mutex(key: str) -> int:
    """同一配置只允许一个实例运行：成功返回互斥锁句柄，已被占用返回 0。"""
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, f"GameBot_task_{key}")
    if not handle:
        return 0
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        ctypes.windll.kernel32.CloseHandle(handle)
        return 0
    return handle


def read_target_player(path: Path, task_group: str, base_task_leaf: str) -> str:
    """读取配置文件的 [tasks.<组>.<任务>] target_player（用于显示与实例锁）。"""
    try:
        with open(path, "rb") as f:
            data = tomllib.load(f)
    except Exception:
        return ""
    return data.get("tasks", {}).get(task_group, {}).get(base_task_leaf, {}).get("target_player", "")


def list_task_options(exe_dir: Path, base_config_name: str, display_prefix: str) -> List[Tuple[str, Optional[Path]]]:
    """[(显示名, 配置路径)]：基础配置（单开）+ 同目录全部变体（<显示名>_<玩家>.toml，多开）。"""
    options = []
    base = exe_dir / base_config_name
    if base.exists():
        options.append((f"{base.name}（单开）", base))
    for f in sorted(exe_dir.glob(f"{display_prefix}_*.toml")):
        options.append((f"{f.name}（多开）", f))
    if not options:
        options.append((f"{display_prefix}（未找到配置文件，使用默认配置）", None))
    return options


def _split_label(label: str) -> Tuple[str, str]:
    """ "钓鱼.toml（单开）" → ("钓鱼.toml", "单开")；无括号标签返回 (原文, "")。"""
    if label.endswith("）") and "（" in label:
        name, tag = label[:-1].rsplit("（", 1)
        return name, tag
    return label, ""


def select_task_config(
    exe_dir: Path,
    base_config_name: str,
    display_prefix: str,
    task_group: str,
    base_task_leaf: str,
) -> Optional[Tuple[str, Optional[Path]]]:
    """弹出配置选择窗口，返回 (显示名, 配置路径)；取消返回 None。

    确认时校验实例互斥锁：有 target_player 按玩家名判重，否则按文件名判重；
    已被占用则在窗口内显示错误提示（不弹系统对话框，保持风格一致）。
    """
    options = list_task_options(exe_dir, base_config_name, display_prefix)
    chosen: List[Tuple[str, Optional[Path]]] = []

    set_dpi_aware()
    root, inner = make_frameless_window()
    make_title_bar(root, inner, f"{display_prefix} · 选择配置", on_close=root.destroy)

    tk.Label(inner, text="选择要运行的配置", bg=BG, fg=TEXT_DIM, font=(FONT, 9), anchor="w").pack(
        fill=tk.X, padx=16, pady=(14, 8)
    )

    # ── 自绘列表：选中行 = 金色左边条 + 浅底 + 亮字；未选中 = 暗字 ──
    # 超出可见行数时用 Canvas 承载并支持滚轮滚动
    visible = min(len(options), _MAX_VISIBLE_ROWS)
    list_canvas = tk.Canvas(inner, bg=BG, highlightthickness=0, bd=0, height=visible * (_ROW_H + 2), width=_WIN_W - 34)
    list_canvas.pack(fill=tk.X, padx=16)
    rows_box = tk.Frame(list_canvas, bg=BG)
    list_canvas.create_window((0, 0), window=rows_box, anchor="nw", width=_WIN_W - 34)
    rows_box.bind("<Configure>", lambda _e: list_canvas.configure(scrollregion=list_canvas.bbox("all")))
    if len(options) > _MAX_VISIBLE_ROWS:
        list_canvas.bind_all("<MouseWheel>", lambda e: list_canvas.yview_scroll(-1 if e.delta > 0 else 1, "units"))

    rows: List[dict] = []
    state = {"sel": 0}

    def _paint(i: int):
        r = rows[i]
        sel = i == state["sel"]
        hover = r["hover"] and not sel
        bg = ROW_SEL if (sel or hover) else BG
        for w in (r["row"], r["name"], r["tag"]):
            w.config(bg=bg)
        r["bar"].config(bg=GOLD if sel else bg)
        r["name"].config(fg=TEXT if (sel or hover) else TEXT_DIM)
        r["tag"].config(fg=GOLD if sel else TEXT_DIM)

    def _select(i: int):
        prev, state["sel"] = state["sel"], i
        error_label.config(text="")
        _paint(prev)
        _paint(i)
        # 键盘切换时保证选中行可见
        if len(options) > _MAX_VISIBLE_ROWS:
            top, bottom = list_canvas.yview()
            first, last = i / len(options), (i + 1) / len(options)
            if first < top:
                list_canvas.yview_moveto(first)
            elif last > bottom:
                list_canvas.yview_moveto(last - (bottom - top))

    def _set_hover(i: int, on: bool):
        rows[i]["hover"] = on
        _paint(i)

    for i, (label, _path) in enumerate(options):
        name, tag = _split_label(label)
        row = tk.Frame(rows_box, bg=BG, height=_ROW_H, cursor="hand2")
        row.pack(fill=tk.X, pady=1)
        row.pack_propagate(False)
        bar = tk.Frame(row, bg=BG, width=3)
        bar.pack(side=tk.LEFT, fill=tk.Y)
        name_lbl = tk.Label(row, text=name, bg=BG, fg=TEXT_DIM, font=(FONT, 10))
        name_lbl.pack(side=tk.LEFT, padx=12)
        tag_lbl = tk.Label(row, text=tag, bg=BG, fg=TEXT_DIM, font=(FONT, 9))
        tag_lbl.pack(side=tk.RIGHT, padx=12)
        rows.append({"row": row, "bar": bar, "name": name_lbl, "tag": tag_lbl, "hover": False})
        for w in (row, bar, name_lbl, tag_lbl):
            w.bind("<Button-1>", lambda _e, k=i: _select(k))
            w.bind("<Double-Button-1>", lambda _e, k=i: (_select(k), _ok()))
            w.bind("<Enter>", lambda _e, k=i: _set_hover(k, True))
            w.bind("<Leave>", lambda _e, k=i: _set_hover(k, False))

    error_label = tk.Label(inner, text="", bg=BG, fg=DANGER, font=(FONT, 9), anchor="w")
    error_label.pack(fill=tk.X, padx=16, pady=(6, 0))

    def _ok():
        label, cfg_path = options[state["sel"]]
        # 同一配置不可重复启动：有 target_player 按玩家名判重，否则按文件名
        target_player = read_target_player(cfg_path, task_group, base_task_leaf) if cfg_path else ""
        handle = _acquire_instance_mutex(target_player or (cfg_path.stem if cfg_path else "default"))
        if not handle:
            error_label.config(text=f"「{_split_label(label)[0]}」已在运行中")
            return
        _INSTANCE_MUTEXES.append(handle)
        # 配置一经确认就切换到任务日志：后续用户配置加载/检查日志不再写入全局默认文件
        from GameBot.utils.logger import setup_log_file

        setup_log_file(f"{display_prefix}-{target_player}" if target_player else display_prefix)
        chosen.append((label, cfg_path))
        root.destroy()

    btns = tk.Frame(inner, bg=BG)
    btns.pack(fill=tk.X, padx=16, pady=(8, 16))
    make_secondary_button(btns, "取消", root.destroy).pack(side=tk.RIGHT)
    make_primary_button(btns, "启动", _ok).pack(side=tk.RIGHT, padx=(0, 10))

    for i in range(len(rows)):
        _paint(i)
    root.bind("<Return>", lambda _e: _ok())
    root.bind("<Escape>", lambda _e: root.destroy())
    root.bind("<Up>", lambda _e: _select(max(0, state["sel"] - 1)))
    root.bind("<Down>", lambda _e: _select(min(len(options) - 1, state["sel"] + 1)))

    # 居中偏上显示；overrideredirect 窗口须主动抢焦点，键盘操作才生效
    root.update_idletasks()
    h = root.winfo_reqheight()
    x = (root.winfo_screenwidth() - _WIN_W) // 2
    y = (root.winfo_screenheight() - h) // 3
    root.geometry(f"{_WIN_W}x{h}+{x}+{y}")
    root.after(50, root.focus_force)

    root.mainloop()
    return chosen[0] if chosen else None
