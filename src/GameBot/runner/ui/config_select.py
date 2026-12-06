"""EXE 启动方案选择窗口 — 与浮窗同一套暗黑风格（runner/ui/theme.py）。

入口流程：
1. list_profile_options — 从用户配置库读取该任务的方案列表（SQLite 用户层）
2. select_profile       — 弹出选择窗口；确认时按方案 id 拿实例互斥锁
   （同一方案只允许一个实例运行），返回方案行 dict

交互：单击选中、双击/回车启动、上下键切换、ESC/关闭/取消退出。

变体 TOML 扫描机制已废弃：方案（profile）为一等公民，账号/英雄/差异参数
全部在用户配置库中，由配置器维护；exe 启动不再读 exe 目录下的变体文件。
"""

import ctypes
import tkinter as tk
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

_INSTANCE_MUTEXES: List[int] = []  # 持有句柄防 GC；进程退出时内核自动释放
_WIN_W = 400
_ROW_H = 36
_MAX_VISIBLE_ROWS = 8

# 无方案回退项：纯出厂继承链运行（无账号/补丁），保留单开默认用法
DEFAULT_OPTION_LABEL = "默认配置（无方案·单开）"


def _acquire_instance_mutex(key: str) -> int:
    """同一方案只允许一个实例运行：成功返回互斥锁句柄，已被占用返回 0。"""
    handle = ctypes.windll.kernel32.CreateMutexW(None, False, f"GameBot_task_{key}")
    if not handle:
        return 0
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        ctypes.windll.kernel32.CloseHandle(handle)
        return 0
    return handle


def list_profile_options(task_key: str, conn=None) -> Tuple[List[Tuple[str, Optional[dict]]], str]:
    """[(显示名, 方案行 或 None)]：DB 该任务启用方案 + 置顶默认配置回退项。

    :return: (选项列表, 错误提示)；库不可用/查询失败时错误提示非空，
        列表仅剩默认配置回退项（不阻断单开应急使用）
    """
    options: List[Tuple[str, Optional[dict]]] = [(DEFAULT_OPTION_LABEL, None)]
    error = ""
    try:
        from GameBot.config.store import connect as open_db
        from GameBot.config.store import list_profiles

        own = conn is None
        if own:
            conn = open_db(migrate_paths=False)  # 任务进程只读快照：补丁路径迁移由配置器执行
        try:
            rows = [p for p in list_profiles(conn, task=task_key) if p.get("enabled", 1)]
        finally:
            if own:
                conn.close()
        for p in rows:
            account = p.get("account") or ""
            label = f"{p['name']}（{account}）" if account else p["name"]
            options.append((label, p))
    except Exception as exc:
        error = f"读取用户配置库失败：{exc}"
    return options, error


def select_profile(task_key: str, display_prefix: str) -> Tuple[Optional[dict], str]:
    """弹出方案选择窗口，返回 (方案行 或 None, 显示标签)；取消返回 (None, "")。

    方案行为 None 表示选择了默认配置（无方案·纯出厂链）。
    确认时校验实例互斥锁：按方案 id 判重（默认配置按任务键）；
    已被占用则在窗口内显示错误提示（不弹系统对话框，保持风格一致）。
    """
    options, load_error = list_profile_options(task_key)
    chosen: List[Tuple[Optional[dict], str]] = []

    set_dpi_aware()
    root, inner = make_frameless_window()
    make_title_bar(root, inner, f"{display_prefix} · 选择方案", on_close=root.destroy)

    tk.Label(inner, text="选择要运行的方案（配置器中维护）", bg=BG, fg=TEXT_DIM, font=(FONT, 9), anchor="w").pack(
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
    state = {"sel": 1 if len(options) > 1 else 0}  # 有方案时默认选中第一个方案而非回退项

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

    def _split_label(label: str) -> Tuple[str, str]:
        """ "方案名（账号）" → ("方案名", "账号")；无括号标签返回 (原文, "")。"""
        if label.endswith("）") and "（" in label:
            name, tag = label[:-1].rsplit("（", 1)
            return name, tag
        return label, ""

    for i, (label, _profile) in enumerate(options):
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

    error_label = tk.Label(inner, text=load_error, bg=BG, fg=DANGER, font=(FONT, 9), anchor="w")
    error_label.pack(fill=tk.X, padx=16, pady=(6, 0))

    def _ok():
        label, profile = options[state["sel"]]
        # 同一方案不可重复启动：按方案 id 判重；默认配置按任务键判重
        mutex_key = f"profile_{profile['id']}" if profile else f"default_{task_key}"
        handle = _acquire_instance_mutex(mutex_key)
        if not handle:
            error_label.config(text=f"「{_split_label(label)[0]}」已在运行中")
            return
        _INSTANCE_MUTEXES.append(handle)
        # 方案一经确认就切换到任务日志：后续加载/检查日志不再写入全局默认文件
        from GameBot.utils.logger import setup_log_file

        account = (profile or {}).get("account") or ""
        setup_log_file(f"{display_prefix}-{account}" if account else display_prefix)
        chosen.append((profile, label))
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
    return chosen[0] if chosen else (None, "")
