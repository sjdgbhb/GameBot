"""同步诊断追踪工具。

默认完全关闭；仅当 GAMEBOT_WGC_TRACE=1 时，在 WGC/OCR 关键边界写
立即 flush 的逐行日志。用于定位 windows_capture.pyd 原生崩溃前最后一个
已完成的 Python 阶段。诊断日志只记录窗口句柄、尺寸、线程和阶段，不记录
账号、配置或 OCR 文本之外的敏感数据。
"""

from __future__ import annotations

import os
import sys
import threading
import time
from pathlib import Path

_lock = threading.Lock()
_TRUE_VALUES = {"1", "true", "yes", "on"}


def trace_enabled() -> bool:
    """WGC 同步诊断追踪是否启用。"""
    return os.environ.get("GAMEBOT_WGC_TRACE", "").strip().lower() in _TRUE_VALUES


def _default_trace_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path.cwd()
    return base / f"wgc_trace_{os.getpid()}.log"


def trace_path() -> Path:
    """当前进程诊断追踪文件路径。"""
    custom = os.environ.get("GAMEBOT_WGC_TRACE_FILE", "").strip()
    return Path(custom) if custom else _default_trace_path()


def trace(message: str):
    """写入一条同步诊断记录；任何写入失败都必须不影响业务。"""
    if not trace_enabled():
        return
    try:
        now = time.time()
        timestamp = time.strftime("%H:%M:%S", time.localtime(now)) + f".{int((now % 1) * 1000):03d}"
        thread = threading.current_thread()
        line = f"{timestamp} pid={os.getpid()} tid={threading.get_ident()}({thread.name}) {message}\n"
        with _lock:
            path = trace_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(line)
                f.flush()
    except Exception:
        # 诊断追踪绝不能改变业务行为；磁盘不可写等情况直接忽略
        pass
