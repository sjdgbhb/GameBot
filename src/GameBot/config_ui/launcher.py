"""任务启动集成 — 按方案拉起任务子进程、状态查询、停止。

复用 exe 入口脚本加 --profile 机制：启动命令为
python exe/<组>/<任务>_exe.py --profile <方案名>。
进程 stdout/stderr 落日志文件，句柄注册到进程表供状态查询与停止。
"""

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_EXE_DIR = _PROJECT_ROOT / "exe"
_LOG_DIR = _PROJECT_ROOT / "logs" / "config_ui"

# task_key（组.任务）→ exe 入口脚本相对路径；未列出的任务不可启动
_ENTRY_MAP = {
    "endless.endless": "endless/endless_exe.py",
    "endless.endless_single": "endless_single/endless_single_exe.py",
    "others.fishing": "fishing/fishing_exe.py",
    "others.fishing_planning": "fishing_planning/fishing_planning_exe.py",
    "others.patrol_loot": "patrol_loot/patrol_loot_exe.py",
    "others.upgrade_stigmata": "upgrade_stigmata/upgrade_stigmata_exe.py",
    "reputation.daily_reputation": "daily_reputation/daily_reputation_exe.py",
}


class ProcessManager:
    """任务进程表：profile_id → 进程信息。非线程安全需求低（FastAPI 线程池串行化程度够）。"""

    def __init__(self):
        self._procs: dict[int, dict] = {}

    def entry_for(self, task_key: str) -> Optional[Path]:
        rel = _ENTRY_MAP.get(task_key)
        if not rel:
            return None
        path = _EXE_DIR / rel
        return path if path.exists() else None

    def command_for(self, profile_name: str, task_key: str, extra_args: Optional[list] = None) -> list:
        """构造任务启动命令；extra_args 以 argv 列表形式追加，不经过 shell 拼接。"""
        entry = self.entry_for(task_key)
        if entry is None:
            raise ValueError(f"任务 {task_key} 无 exe 入口，不可启动")
        args = list(extra_args or [])
        if any(not isinstance(arg, str) or not arg for arg in args):
            raise ValueError("附加启动参数必须是非空字符串列表")
        return [sys.executable, str(entry), "--profile", profile_name, *args]

    def launch(
        self,
        profile_id: int,
        profile_name: str,
        task_key: str,
        cmd_override: Optional[list] = None,
        extra_args: Optional[list] = None,
    ) -> dict:
        """拉起任务进程；cmd_override 供测试注入假命令。"""
        if profile_id in self._procs and self._procs[profile_id]["proc"].poll() is None:
            raise ValueError(f"方案 {profile_name} 已在运行")
        if cmd_override is not None:
            cmd = cmd_override
        else:
            cmd = self.command_for(profile_name, task_key, extra_args=extra_args)
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_path = _LOG_DIR / f"profile{profile_id}_{int(time.time())}.log"
        log_fh = open(log_path, "w", encoding="utf-8")
        child_env = os.environ.copy()
        child_env["GAMEBOT_LAUNCH_TS"] = str(time.time())
        proc = subprocess.Popen(
            cmd,
            stdout=log_fh,
            stderr=subprocess.STDOUT,
            cwd=str(_PROJECT_ROOT),
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            env=child_env,
        )
        info = {
            "proc": proc,
            "log_fh": log_fh,
            "log_path": str(log_path),
            "pid": proc.pid,
            "profile_id": profile_id,
            "profile_name": profile_name,
            "task": task_key,
            "started_at": time.time(),
        }
        self._procs[profile_id] = info
        return self.status(profile_id)

    def status(self, profile_id: int) -> Optional[dict]:
        info = self._procs.get(profile_id)
        if info is None:
            return None
        rc = info["proc"].poll()
        if rc is not None and not info.get("_reaped"):
            info["_reaped"] = True
            try:
                info["log_fh"].close()
            except Exception:
                pass
        return {
            "profile_id": profile_id,
            "profile_name": info["profile_name"],
            "task": info["task"],
            "pid": info["pid"],
            "running": rc is None,
            "returncode": rc,
            "started_at": info["started_at"],
            "log_path": info["log_path"],
        }

    def status_all(self) -> list[dict]:
        return [s for pid in sorted(self._procs) if (s := self.status(pid)) is not None]

    def stop(self, profile_id: int) -> dict:
        info = self._procs.get(profile_id)
        if info is None:
            raise KeyError(f"方案 {profile_id} 无运行记录")
        if info["proc"].poll() is None:
            info["proc"].terminate()
            try:
                info["proc"].wait(timeout=5)
            except subprocess.TimeoutExpired:
                info["proc"].kill()
                info["proc"].wait(timeout=5)
        return self.status(profile_id)


process_manager = ProcessManager()
