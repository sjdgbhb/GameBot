"""config_ui launcher 单元测试。"""

import subprocess
import sys
import time
from pathlib import Path

from GameBot.config_ui import launcher
from GameBot.config_ui.launcher import ProcessManager


class _DummyProcess:
    pid = 12345

    def poll(self):
        return None


def test_launch_injects_launch_timestamp_and_preserves_process_shape(monkeypatch, tmp_path):
    captured = {}

    def fake_popen(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return _DummyProcess()

    monkeypatch.setattr(launcher.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(launcher, "_LOG_DIR", tmp_path)
    monkeypatch.setenv("GAMEBOT_LAUNCH_TS", "1.0")

    pm = ProcessManager()
    before = time.time()
    result = pm.launch(1, "测试方案", "others.fishing_planning", cmd_override=[sys.executable, "-c", "pass"])

    assert result["pid"] == 12345
    assert captured["cmd"] == [sys.executable, "-c", "pass"]
    kwargs = captured["kwargs"]
    assert kwargs["cwd"] == str(launcher._PROJECT_ROOT)
    assert kwargs["stderr"] == subprocess.STDOUT
    assert hasattr(kwargs["stdout"], "write")
    assert kwargs["creationflags"] == (subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    launch_ts = float(kwargs["env"]["GAMEBOT_LAUNCH_TS"])
    assert before <= launch_ts <= time.time()
    assert kwargs["env"]["GAMEBOT_LAUNCH_TS"] != "1.0"
    assert Path(result["log_path"]).parent == tmp_path
