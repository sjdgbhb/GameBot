"""WGC Windows 10 崩溃最小诊断探针。

用法示例：
    wgc_probe.exe list
    wgc_probe.exe same
    wgc_probe.exe separate
    wgc_probe.exe serial

same/serial/separate 不传 hwnd 时自动选择前两个可见窗口；也可以显式传入十进制或 0x 十六进制 hwnd。
每个模式都会把逐步日志写入 wgc_probe*.log；原生崩溃时最后一行日志就是崩溃前所处阶段。
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import subprocess
import sys
import threading
import time
import traceback
import types
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import numpy as np

os.environ.setdefault("RUST_BACKTRACE", "1")

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32
_EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

_user32.EnumWindows.argtypes = [_EnumWindowsProc, wintypes.LPARAM]
_user32.EnumWindows.restype = wintypes.BOOL
_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowTextW.restype = ctypes.c_int
_user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
_user32.GetWindowTextLengthW.restype = ctypes.c_int
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsWindow.restype = wintypes.BOOL
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsWindowVisible.restype = wintypes.BOOL
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetWindowRect.restype = wintypes.BOOL
_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetClientRect.restype = wintypes.BOOL
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.IsIconic.restype = wintypes.BOOL
_user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.GetWindowLongPtrW.restype = ctypes.c_longlong


class ProbeLog:
    """逐行 flush 的探针日志，尽量保证原生崩溃前的最后一行落盘。"""

    def __init__(self, path: Path):
        self.path = path
        self._fp = open(path, "a", encoding="utf-8")

    def log(self, message: str):
        line = f"{datetime.now().strftime('%H:%M:%S.%f')[:-3]} {message}"
        try:
            print(line, flush=True)
        except (OSError, ValueError):
            pass
        self._fp.write(line + "\n")
        self._fp.flush()
        try:
            os.fsync(self._fp.fileno())
        except OSError:
            pass

    def close(self):
        self._fp.close()


def default_log_dir() -> Path:
    """日志目录：EXE 模式固定在 exe 旁，开发模式使用当前工作目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def parse_hwnd(text: str) -> int:
    return int(text, 0)


def list_windows() -> list[dict]:
    result = []
    console_hwnd = _kernel32.GetConsoleWindow()

    @_EnumWindowsProc
    def _enum(hwnd, lparam):
        if hwnd == console_hwnd or not _user32.IsWindowVisible(hwnd):
            return True
        length = _user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        _user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title or title in {"Program Manager", "Windows Input Experience"}:
            return True
        rc = wintypes.RECT()
        if not _user32.GetWindowRect(hwnd, ctypes.byref(rc)):
            return True
        width, height = rc.right - rc.left, rc.bottom - rc.top
        if width < 100 or height < 80:
            return True
        result.append({"hwnd": hwnd, "title": title, "width": width, "height": height})
        return True

    _user32.EnumWindows(_enum, 0)
    return result


def inspect_window(hwnd: int) -> dict:
    """用原始 Win32 API 读取单个窗口状态，不做可见性/尺寸过滤。"""
    info = {"hwnd": hwnd, "exists": bool(_user32.IsWindow(hwnd))}
    if not info["exists"]:
        return info

    length = _user32.GetWindowTextLengthW(hwnd)
    text_buf = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, text_buf, length + 1)
    class_buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, class_buf, 256)
    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

    win_rect = wintypes.RECT()
    has_win_rect = bool(_user32.GetWindowRect(hwnd, ctypes.byref(win_rect)))
    client_rect = wintypes.RECT()
    has_client_rect = bool(_user32.GetClientRect(hwnd, ctypes.byref(client_rect)))

    info.update(
        {
            "title": text_buf.value,
            "class": class_buf.value,
            "pid": int(pid.value),
            "visible": bool(_user32.IsWindowVisible(hwnd)),
            "iconic": bool(_user32.IsIconic(hwnd)),
            "win_rect": (win_rect.left, win_rect.top, win_rect.right, win_rect.bottom) if has_win_rect else None,
            "client_size": (client_rect.right, client_rect.bottom) if has_client_rect else None,
            "style": int(_user32.GetWindowLongPtrW(hwnd, -16)),
            "exstyle": int(_user32.GetWindowLongPtrW(hwnd, -20)),
        }
    )
    return info


def command_inspectkk(args, log: ProbeLog) -> int:
    """列出所有 KK 同源顶层窗口，包括不可见/零尺寸窗口。"""
    target_title = "KK官方对战平台"
    target_class = "Qt5152QWindowIcon"
    if args.hwnds:
        infos = [inspect_window(parse_hwnd(text)) for text in args.hwnds]
        log.log(f"检查手动指定 hwnd: {[item['hwnd'] for item in infos]}")
    else:
        infos = []

        @_EnumWindowsProc
        def _enum(hwnd, lparam):
            item = inspect_window(hwnd)
            if item.get("title") == target_title or item.get("class") == target_class:
                infos.append(item)
            return True

        _user32.EnumWindows(_enum, 0)

    for item in infos:
        if not item["exists"]:
            log.log(f"hwnd={item['hwnd']} 不存在或已销毁")
            continue
        win_rect = item["win_rect"]
        if win_rect:
            win_size = f"{win_rect[2] - win_rect[0]}x{win_rect[3] - win_rect[1]}"
        else:
            win_size = "unknown"
        log.log(
            f"hwnd={item['hwnd']} pid={item['pid']} visible={item['visible']} iconic={item['iconic']} "
            f"win={win_rect} {win_size} client={item['client_size']} class={item['class']!r} "
            f"title={item['title']!r} style=0x{item['style']:X} exstyle=0x{item['exstyle']:X}"
        )
    log.log(f"RESULT_OK inspectkk count={len(infos)}")
    return 0


def select_two_windows(log: ProbeLog) -> tuple[int, int]:
    windows = list_windows()
    log.log("可见窗口候选：")
    for item in windows:
        log.log(f"  hwnd={item['hwnd']} (0x{item['hwnd']:X}) {item['width']}x{item['height']} title={item['title']}")
    if len(windows) < 2:
        raise RuntimeError("可见窗口不足 2 个；请打开记事本/资源管理器等两个窗口后再运行，或手动传入 hwnd")
    first, second = windows[0], windows[1]
    log.log(f"自动选择窗口1: hwnd={first['hwnd']} title={first['title']}")
    log.log(f"自动选择窗口2: hwnd={second['hwnd']} title={second['title']}")
    return first["hwnd"], second["hwnd"]


def install_cv2_stub():
    try:
        import cv2  # noqa: F401

        return
    except ModuleNotFoundError:
        pass
    module = types.ModuleType("cv2")

    def _unsupported_imwrite(*args, **kwargs):
        raise RuntimeError("诊断探针不支持 save_as_image")

    module.imwrite = _unsupported_imwrite
    sys.modules["cv2"] = module


class CaptureSession:
    """单个 WGC 捕获会话；帧处理模仿生产逻辑，整帧复制。"""

    UNSUPPORTED_SETTINGS = (
        ("Toggling the capture border is not supported", "draw_border", "关闭捕获边框"),
        ("Toggling cursor capture is not supported", "cursor_capture", "关闭光标捕获"),
        ("Setting a minimum update interval is not supported", "minimum_update_interval", "设置最小出帧间隔"),
    )

    def __init__(self, hwnd: int, label: str, log: ProbeLog):
        self.hwnd = hwnd
        self.label = label
        self.log = log
        self.frames = 0
        self.bytes_copied = 0
        self.closed_events = 0
        self.capture = None
        self.control = None
        self.first_frame = threading.Event()
        self.latest = None

    def _on_frame(self, frame, capture_control):
        # 生产代码必须复制整帧；这里同样复制以复现 CPU/内存/回调压力
        data = np.array(frame.frame_buffer, copy=True)
        self.latest = data
        self.frames += 1
        self.bytes_copied += data.nbytes
        self.first_frame.set()

    def _on_closed(self):
        self.closed_events += 1
        self.log.log(f"[{self.label}] closed_handler: hwnd={self.hwnd}")

    def start(self):
        install_cv2_stub()
        from windows_capture import WindowsCapture

        kwargs = {
            "cursor_capture": False,
            "draw_border": False,
            "minimum_update_interval": None,
            "window_hwnd": self.hwnd,
        }
        while True:
            self.log.log(f"[{self.label}] 创建 WindowsCapture: hwnd={self.hwnd}, kwargs={kwargs}")
            capture = WindowsCapture(**kwargs)
            capture.frame_handler = self._on_frame
            capture.closed_handler = self._on_closed
            self.log.log(f"[{self.label}] 调用 start_free_threaded 前")
            try:
                self.control = capture.start_free_threaded()
                self.capture = capture
                break
            except Exception as exc:
                message = str(exc)
                fallback = next((item for item in self.UNSUPPORTED_SETTINGS if item[0] in message), None)
                if fallback is not None and kwargs[fallback[1]] is not None:
                    kwargs[fallback[1]] = None
                    self.log.log(f"[{self.label}] 不支持{fallback[2]}，降级为系统默认后重试")
                    continue
                self.log.log(f"[{self.label}] start_free_threaded 抛错: {exc}")
                raise
        self.log.log(f"[{self.label}] start_free_threaded 已返回，等待首帧")
        if not self.first_frame.wait(5):
            raise RuntimeError(f"[{self.label}] 启动后 5s 未收到首帧")
        self.log.log(f"[{self.label}] 已收到首帧")

    def stop(self) -> bool:
        if self.control is None:
            return True
        self.log.log(f"[{self.label}] 调用 control.stop/wait 前")
        done = threading.Event()
        error = []

        def _stop():
            try:
                self.control.stop()
                self.control.wait()
            except Exception as exc:  # noqa: BLE001 - 探针需要记录一切异常
                error.append(exc)
            finally:
                done.set()

        threading.Thread(target=_stop, daemon=True, name=f"{self.label}-stop").start()
        if not done.wait(5):
            self.log.log(f"[{self.label}] control.stop/wait 超时 5s")
            return False
        if error:
            self.log.log(f"[{self.label}] control.stop/wait 异常: {error[0]}")
            return False
        self.log.log(f"[{self.label}] control.stop/wait 已完成")
        return True

    def stats(self) -> dict:
        return {
            "hwnd": self.hwnd,
            "frames": self.frames,
            "bytes_copied": self.bytes_copied,
            "closed_events": self.closed_events,
        }


def wait_capture(session: CaptureSession, seconds: float, log: ProbeLog):
    deadline = time.time() + seconds
    next_report = time.time() + 2
    while time.time() < deadline:
        time.sleep(0.1)
        if time.time() >= next_report:
            log.log(
                f"[{session.label}] 运行中 frames={session.frames} copied={session.bytes_copied / 1024 / 1024:.1f}MB"
            )
            next_report += 2
    log.log(f"[{session.label}] 捕获时长结束 frames={session.frames}")


def capture_one(hwnd: int, label: str, seconds: float, log: ProbeLog) -> dict:
    session = CaptureSession(hwnd, label, log)
    session.start()
    wait_capture(session, seconds, log)
    stopped = session.stop()
    result = session.stats()
    result["stopped"] = stopped
    return result


def command_same(args, log: ProbeLog) -> int:
    hwnd1, hwnd2 = resolve_hwnds(args, log)
    log.log(f"=== same 模式：同进程同时捕获 hwnd={hwnd1}, hwnd={hwnd2} ===")
    first = CaptureSession(hwnd1, "same-1", log)
    second = CaptureSession(hwnd2, "same-2", log)
    log.log("开始启动第一个会话")
    first.start()
    log.log("第一个会话已启动，开始启动第二个会话")
    second.start()
    log.log("两个会话均已启动（关键阶段）")
    deadline = time.time() + args.seconds
    next_report = time.time() + 2
    while time.time() < deadline:
        time.sleep(0.1)
        if time.time() >= next_report:
            log.log(f"同时运行中 frames1={first.frames} frames2={second.frames}")
            next_report += 2
    log.log("准备关闭第一个会话")
    first.stop()
    log.log("准备关闭第二个会话")
    second.stop()
    log.log(f"RESULT_OK same first={first.stats()} second={second.stats()}")
    return 0


def resolve_multi_hwnds(args, log: ProbeLog) -> list[int]:
    if args.hwnds:
        hwnds = [parse_hwnd(text) for text in args.hwnds]
        log.log(f"使用手动指定窗口: hwnds={hwnds}")
        return hwnds
    windows = [w for w in list_windows() if w["title"] == "KK官方对战平台"]
    hwnds = [w["hwnd"] for w in windows]
    log.log(f"自动识别 KK 窗口: hwnds={hwnds}")
    if len(hwnds) < 3:
        raise RuntimeError("可见 KK 窗口不足 3 个；请从生产 trace 的 kk.room.candidates 行手动传入 3/4 个 hwnd")
    return hwnds


def command_multi(args, log: ProbeLog) -> int:
    hwnds = resolve_multi_hwnds(args, log)
    log.log(f"=== multi 模式：同进程并发启动 {len(hwnds)} 个 WGC 会话 hwnds={hwnds} ===")
    sessions = []
    for index, hwnd in enumerate(hwnds, 1):
        log.log(f"准备启动第 {index}/{len(hwnds)} 个会话: hwnd={hwnd}, 当前已活跃={len(sessions)}")
        session = CaptureSession(hwnd, f"multi-{index}", log)
        session.start()
        sessions.append(session)
        log.log(f"第 {index}/{len(hwnds)} 个会话已启动: hwnd={hwnd}, 当前活跃={len(sessions)}")
    log.log(f"全部 {len(sessions)} 个会话均已启动（关键阶段）")
    deadline = time.time() + args.seconds
    next_report = time.time() + 2
    while time.time() < deadline:
        time.sleep(0.1)
        if time.time() >= next_report:
            frames = [session.frames for session in sessions]
            log.log(f"multi 运行中 frames={frames}")
            next_report += 2
    for index, session in enumerate(sessions, 1):
        log.log(f"准备关闭第 {index}/{len(sessions)} 个会话")
        session.stop()
    stats = [session.stats() for session in sessions]
    log.log(f"RESULT_OK multi count={len(sessions)} stats={json.dumps(stats, ensure_ascii=False)}")
    return 0


def command_serial(args, log: ProbeLog) -> int:
    hwnd1, hwnd2 = resolve_hwnds(args, log)
    log.log(f"=== serial 模式：同进程串行捕获 hwnd={hwnd1}, hwnd={hwnd2} ===")
    results = []
    for round_index in range(1, args.rounds + 1):
        log.log(f"第 {round_index}/{args.rounds} 轮")
        results.append(capture_one(hwnd1, f"serial-r{round_index}-w1", args.seconds, log))
        time.sleep(0.3)
        results.append(capture_one(hwnd2, f"serial-r{round_index}-w2", args.seconds, log))
        time.sleep(0.3)
    log.log(f"RESULT_OK serial results={json.dumps(results, ensure_ascii=False)}")
    return 0


def build_ocr_engine(log: ProbeLog):
    log.log("初始化 RapidOCR 前")
    from rapidocr import RapidOCR

    params = {
        "Global.use_cls": False,
        "Global.log_level": "ERROR",
        "Det.limit_type": "max",
        "Det.limit_side_len": 960,
        "EngineConfig.onnxruntime.use_cuda": False,
    }
    engine = RapidOCR(params=params)
    log.log("RapidOCR 初始化完成")
    return engine


def ocr_test_image(session: CaptureSession) -> np.ndarray:
    arr = session.latest
    if arr is None:
        raise RuntimeError(f"[{session.label}] 尚无最新帧")
    height, width = arr.shape[:2]
    x1, y1 = 100, 120
    x2, y2 = min(width, 300), min(height, 180)
    if x2 <= x1 or y2 <= y1:
        raise RuntimeError(f"[{session.label}] 帧尺寸过小: {width}x{height}")
    crop = arr[y1:y2, x1:x2, :]
    return np.ascontiguousarray(crop[:, :, [2, 1, 0]])


def command_ocr(args, log: ProbeLog) -> int:
    hwnd1, hwnd2 = resolve_hwnds(args, log)
    log.log(f"=== ocr 模式：同进程双 WGC + RapidOCR 推理 hwnd={hwnd1}, hwnd={hwnd2} ===")
    engine = build_ocr_engine(log)
    first = CaptureSession(hwnd1, "ocr-1", log)
    second = CaptureSession(hwnd2, "ocr-2", log)
    first.start()
    second.start()
    log.log("两个会话均已启动，开始 OCR 压力循环（关键阶段）")
    deadline = time.time() + args.seconds
    count = 0
    errors = 0
    total_ms = 0.0
    next_report = time.time() + 2
    while time.time() < deadline:
        for session in (first, second):
            try:
                img = ocr_test_image(session)
                started = time.perf_counter()
                result = engine(img)
                elapsed_ms = (time.perf_counter() - started) * 1000
                total_ms += elapsed_ms
                count += 1
                txts = getattr(result, "txts", None) or []
                if count <= 3 or count % 20 == 0:
                    log.log(f"OCR#{count}: {session.label} {elapsed_ms:.1f}ms texts={len(txts)}")
            except Exception as exc:
                errors += 1
                if errors <= 5:
                    log.log(f"OCR 异常({errors}): {session.label}: {exc}")
            if time.time() >= deadline:
                break
        if time.time() >= next_report:
            avg = total_ms / count if count else 0
            log.log(
                f"OCR 压力运行中 count={count} errors={errors} avg={avg:.1f}ms frames1={first.frames} frames2={second.frames}"
            )
            next_report += 2
    log.log("准备关闭第一个会话")
    first.stop()
    log.log("准备关闭第二个会话")
    second.stop()
    avg = total_ms / count if count else 0
    log.log(
        f"RESULT_OK ocr count={count} errors={errors} avg={avg:.1f}ms first={first.stats()} second={second.stats()}"
    )
    return 0


def command_gil(args, log: ProbeLog) -> int:
    hwnd1, hwnd2 = resolve_hwnds(args, log)
    log.log(f"=== gil 模式：同进程双 WGC + Python CPU/GIL 压力 hwnd={hwnd1}, hwnd={hwnd2} ===")
    first = CaptureSession(hwnd1, "gil-1", log)
    second = CaptureSession(hwnd2, "gil-2", log)
    first.start()
    second.start()
    log.log("两个会话均已启动，开始 Python CPU/GIL 压力循环（关键阶段）")
    deadline = time.time() + args.seconds
    next_report = time.time() + 2
    loops = 0
    value = 0
    while time.time() < deadline:
        for i in range(2000):
            value += i * i
        loops += 1
        if time.time() >= next_report:
            log.log(f"GIL 压力运行中 loops={loops} frames1={first.frames} frames2={second.frames}")
            next_report += 2
    log.log(f"GIL 压力结束 loops={loops} checksum={value % 1000003}")
    log.log("准备关闭第一个会话")
    first.stop()
    log.log("准备关闭第二个会话")
    second.stop()
    log.log(f"RESULT_OK gil loops={loops} first={first.stats()} second={second.stats()}")
    return 0


def worker_command(args) -> int:
    log_path = Path(args.log_file) if args.log_file else default_log_dir() / f"wgc_probe_worker_{os.getpid()}.log"
    log = ProbeLog(log_path)
    try:
        write_system_header(log, f"worker hwnd={args.hwnd}")
        result = capture_one(args.hwnd, f"worker-{args.hwnd}", args.seconds, log)
        log.log(f"WORKER_OK result={json.dumps(result, ensure_ascii=False)}")
        return 0
    except Exception:
        log.log("WORKER_EXCEPTION\n" + traceback.format_exc())
        return 2
    finally:
        log.close()


def command_separate(args, log: ProbeLog) -> int:
    hwnd1, hwnd2 = resolve_hwnds(args, log)
    log.log(f"=== separate 模式：两个独立子进程分别捕获 hwnd={hwnd1}, hwnd={hwnd2} ===")
    if getattr(sys, "frozen", False):
        base_cmd = [sys.executable]
    else:
        base_cmd = [sys.executable, str(Path(__file__).resolve())]

    children = []
    for index, hwnd in enumerate((hwnd1, hwnd2), start=1):
        worker_log = default_log_dir() / f"wgc_probe_separate_{index}_{hwnd}.log"
        if worker_log.exists():
            worker_log.unlink()
        cmd = base_cmd + [
            "worker",
            str(hwnd),
            "--seconds",
            str(args.seconds),
            "--log-file",
            str(worker_log),
        ]
        log.log(f"启动子进程 {index}: pid 待定 hwnd={hwnd} log={worker_log}")
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        log.log(f"子进程 {index} 已启动: pid={proc.pid}")
        children.append((index, hwnd, proc, worker_log))

    ok = True
    for index, hwnd, proc, worker_log in children:
        try:
            stdout, stderr = proc.communicate(timeout=args.seconds + 15)
            timeout = False
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
            timeout = True
        code = proc.returncode
        if timeout or code != 0:
            ok = False
        log.log(
            f"子进程 {index} 结束: hwnd={hwnd}, pid={proc.pid}, returncode={code}, "
            f"hex=0x{(code or 0) & 0xFFFFFFFF:08X}, timeout={timeout}"
        )
        if stdout.strip():
            log.log(f"子进程 {index} stdout_tail={stdout.strip()[-500:]}")
        if stderr.strip():
            log.log(f"子进程 {index} stderr_tail={stderr.strip()[-500:]}")
        if worker_log.exists():
            try:
                tail = worker_log.read_text(encoding="utf-8", errors="replace")[-1000:]
                log.log(f"子进程 {index} 日志尾部:\n{tail}")
            except OSError as exc:
                log.log(f"读取子进程日志失败: {exc}")

    if ok:
        log.log("RESULT_OK separate 两个子进程均正常完成")
        return 0
    log.log("RESULT_FAIL separate 至少一个子进程异常退出/超时")
    return 1


def resolve_hwnds(args, log: ProbeLog) -> tuple[int, int]:
    if args.hwnd1 is not None and args.hwnd2 is not None:
        hwnd1, hwnd2 = parse_hwnd(args.hwnd1), parse_hwnd(args.hwnd2)
        log.log(f"使用手动指定窗口: hwnd1={hwnd1}, hwnd2={hwnd2}")
        return hwnd1, hwnd2
    return select_two_windows(log)


def write_system_header(log: ProbeLog, mode: str):
    log.log(f"探针启动: mode={mode}, pid={os.getpid()}, python={sys.version.split()[0]}")
    log.log(f"系统: {platform.platform()}, windows_version={sys.getwindowsversion()}")
    log.log(f"frozen={getattr(sys, 'frozen', False)}, executable={sys.executable}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="WGC Windows 10 崩溃最小诊断探针",
        epilog="示例：wgc_probe.exe list / same / separate / serial；可追加两个 hwnd 参数。",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="列出可作为捕获目标的可见窗口")
    inspect = sub.add_parser("inspectkk", help="列出全部 KK 同源窗口（含不可见窗口）")
    inspect.add_argument("hwnds", nargs="*", help="可选：只检查指定 hwnd 列表")

    for name, help_text in (
        ("same", "同进程同时捕获两个窗口"),
        ("separate", "两个独立子进程分别捕获一个窗口"),
        ("serial", "同进程串行捕获并关闭两个窗口"),
        ("ocr", "同进程双捕获并并发执行 RapidOCR 推理"),
        ("gil", "同进程双捕获并并发执行 Python CPU/GIL 压力"),
        ("multi", "同进程并发捕获任意数量窗口"),
    ):
        p = sub.add_parser(name, help=help_text)
        if name == "multi":
            p.add_argument("hwnds", nargs="*", help="窗口 hwnd 列表（十进制或 0x 十六进制）")
        else:
            p.add_argument("hwnd1", nargs="?", help="第一个窗口 hwnd（十进制或 0x 十六进制）")
            p.add_argument("hwnd2", nargs="?", help="第二个窗口 hwnd（十进制或 0x 十六进制）")
        p.add_argument("--seconds", type=float, default=8.0, help="捕获时长（秒）")
        if name == "serial":
            p.add_argument("--rounds", type=int, default=2, help="串行重复轮数")

    worker = sub.add_parser("worker", help=argparse.SUPPRESS)
    worker.add_argument("hwnd", type=parse_hwnd)
    worker.add_argument("--seconds", type=float, default=8.0)
    worker.add_argument("--log-file", default="")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "worker":
        return worker_command(args)

    log_path = default_log_dir() / f"wgc_probe_{args.command}.log"
    log = ProbeLog(log_path)
    try:
        write_system_header(log, args.command)
        log.log(f"日志文件: {log_path.resolve()}")
        if args.command == "list":
            windows = list_windows()
            for item in windows:
                log.log(
                    f"hwnd={item['hwnd']} (0x{item['hwnd']:X}) {item['width']}x{item['height']} title={item['title']}"
                )
            log.log(f"RESULT_OK list count={len(windows)}")
            return 0
        if args.command == "inspectkk":
            return command_inspectkk(args, log)
        if args.command == "same":
            return command_same(args, log)
        if args.command == "separate":
            return command_separate(args, log)
        if args.command == "serial":
            return command_serial(args, log)
        if args.command == "ocr":
            return command_ocr(args, log)
        if args.command == "gil":
            return command_gil(args, log)
        if args.command == "multi":
            return command_multi(args, log)
        raise RuntimeError(f"未知命令: {args.command}")
    except Exception:
        log.log("PROBE_EXCEPTION\n" + traceback.format_exc())
        return 2
    finally:
        log.close()


if __name__ == "__main__":
    raise SystemExit(main())
