"""钓鱼规划 EXE 入口 — 由配置器以 `--profile` 非交互启动。

实际参数解析、方案激活与执行流程复用
`GameBot.runner.tasks.war3.jiubing2.others.fishing_planning`，避免入口逻辑分叉。
"""

import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    EXE_DIR = Path(sys.executable).parent
    BUNDLED_DIR = Path(sys._MEIPASS) / "config" / "data"
else:
    EXE_DIR = Path(__file__).resolve().parent
    BUNDLED_DIR = EXE_DIR.parent.parent / "src" / "GameBot" / "config" / "data"

from GameBot.config import config

config.config_path = BUNDLED_DIR
if getattr(sys, "frozen", False):
    config._project_root_override = EXE_DIR

from GameBot.runner.tasks.war3.jiubing2.others.fishing_planning import main

if __name__ == "__main__":
    main()
